import glob
import json
import os
import shutil
import subprocess

from django.conf import settings
from django.tasks import task

from .models import Analyses, Notification


# Internal Helpers

def _get_version_param(package_version):
    return package_version.strip() if (package_version and package_version.strip()) else "latest"


def _update_step(analysis, progress, step_text, analysis_type=None):
    if analysis_type:
        analysis.analysis_type = analysis_type
    analysis.progress = progress
    analysis.current_step = step_text
    analysis.save()


def _is_cancelled(analysis):
    analysis.refresh_from_db()
    return analysis.status == "cancelled"


def _mark_completed(analysis, title, message, link):
    analysis.progress = 100
    analysis.current_step = "Completed!"
    analysis.status = "completed"
    analysis.save()

    Notification.objects.create(
        user=analysis.user,
        analysis=analysis,
        title=title,
        message=message,
        link=link,
    )


def _mark_failed(analysis, step_text, title, message, link="/analyses/"):
    analysis.status = "failed"
    analysis.progress = 0
    analysis.current_step = step_text
    analysis.save()

    Notification.objects.create(
        user=analysis.user,
        analysis=analysis,
        title=title,
        message=message,
        link=link,
    )


def _has_valid_bridges(bridges_file):
    if not (os.path.exists(bridges_file) and os.path.getsize(bridges_file) > 0):
        return False
    try:
        with open(bridges_file, "r", encoding="utf-8") as f:
            data = json.load(f)
            return bool(data.get("bridges"))
    except Exception:
        return False


def _execute_gasket(package_name, version_param, use_cache=False):
    gasket_folder = os.path.join(
        settings.BASE_DIR,
        "static",
        f"gasket_analysis_{package_name}_{version_param}",
    )
    bridges_file = os.path.join(gasket_folder, f"bridges_{package_name}.json")
    gasket_script = os.path.join(settings.BASE_DIR, "analyze_gasket.sh")

    if use_cache and _has_valid_bridges(bridges_file):
        return True, gasket_folder

    subprocess.run(
        [gasket_script, package_name, version_param],
        cwd=settings.BASE_DIR,
        timeout=300,
    )

    if _has_valid_bridges(bridges_file):
        return True, gasket_folder

    if os.path.exists(gasket_folder):
        shutil.rmtree(gasket_folder, ignore_errors=True)
    return False, gasket_folder


# Background Tasks
@task
def run_gasket_analysis(package_name, package_version=None, analysis_id=None):
    analysis = Analyses.objects.filter(id=analysis_id).first()
    if not analysis:
        return "Analysis record not found."

    version_param = _get_version_param(package_version)

    try:
        _update_step(analysis, 25, f"Running Gasket & extracting C/C++ bridges for {package_name}@{version_param}...")

        has_bridges, _ = _execute_gasket(package_name, version_param, use_cache=False)

        if _is_cancelled(analysis):
            return f"Gasket analysis for {package_name} was cancelled."

        _update_step(analysis, 75, "Validating extracted native bridges...")

        if not has_bridges:
            _mark_failed(
                analysis,
                step_text="No bridges found (or package failed to build)",
                title="Gasket Analysis - No Bridges",
                message=f"No bridges found for {package_name} ({version_param}).",
            )
            return f"No bridges found for {package_name}; marked as failed."

        _mark_completed(
            analysis,
            title="Gasket Analysis Complete",
            message=f"Your gasket analysis for {package_name} ({version_param}) is complete!",
            link=f"/results_gasket/{analysis.id}/",
        )
        return f"Analysis for {package_name} completed."

    except Exception as e:
        _mark_failed(
            analysis,
            step_text=f"Gasket Failed: {str(e)}",
            title="Gasket Analysis Failed",
            message=f"Gasket analysis for {package_name} ({version_param}) failed.",
        )
        return f"Gasket failed: {e}"


@task
def run_jelly_analysis(package_name, package_version=None, analysis_id=None):
    analysis = Analyses.objects.filter(id=analysis_id).first()
    if not analysis:
        return "Analysis record not found."

    version_param = _get_version_param(package_version)
    jelly_script = os.path.join(settings.BASE_DIR, "analyze_jelly.sh")

    try:
        _update_step(analysis, 30, f"Building JavaScript Call Graph for {package_name}@{version_param}...")

        subprocess.run(
            [jelly_script, package_name, version_param],
            cwd=settings.BASE_DIR,
            check=True,
            timeout=300,
        )

        if _is_cancelled(analysis):
            return f"Jelly analysis for {package_name} was cancelled."

        _mark_completed(
            analysis,
            title="Jelly Analysis Complete",
            message=f"Your jelly analysis for {package_name} ({version_param}) is complete!",
            link=f"/results/{analysis.id}/",
        )
        return f"Analysis for {package_name} completed."

    except Exception as e:
        _mark_failed(
            analysis,
            step_text=f"Jelly Failed: {str(e)}",
            title="Jelly Analysis Failed",
            message=f"Jelly analysis for {package_name} ({version_param}) failed.",
        )
        return f"Jelly failed: {e}"


@task
def run_cross_language_analysis(package_name, package_version=None, analysis_id=None):
    analysis = Analyses.objects.filter(id=analysis_id).first()
    if not analysis:
        return "Analysis record not found."

    version_param = _get_version_param(package_version)

    expected_ghidra_file = os.path.join(settings.BASE_DIR, "static", f"ghidra_{package_name}.json")
    cross_script = os.path.join(settings.BASE_DIR, "analyze_cross.sh")
    jelly_script = os.path.join(settings.BASE_DIR, "analyze_jelly.sh")
    ghidra_script = str(settings.BASE_DIR.parent / "ghidra-callgraph" / "ghidra.sh")

    try:
        _update_step(analysis, 10, "Running Gasket Analysis (Extracting Bridges)...")

        has_bridges = False
        try:
            has_bridges, gasket_folder = _execute_gasket(package_name, version_param, use_cache=True)
        except Exception as e:
            print(f"[GASKET SKIPPED] Gasket failed or no native bindings: {e}")
            gasket_folder = os.path.join(settings.BASE_DIR, "static", f"gasket_analysis_{package_name}_{version_param}")

        if _is_cancelled(analysis):
            return f"Cross-language analysis for {package_name} was cancelled."

        _update_step(analysis, 35, "Searching for Native .node binary...")

        jelly_folder = os.path.join(settings.BASE_DIR, "static", f"analysis_{package_name}_{version_param}")
        user_node_modules = os.path.join(os.path.expanduser("~"), "node_modules", package_name)
        all_node_files = (
            glob.glob(f"{gasket_folder}/**/*.node", recursive=True)
            + glob.glob(f"{jelly_folder}/**/*.node", recursive=True)
            + glob.glob(f"{user_node_modules}/**/*.node", recursive=True)
        )

        has_node = bool(all_node_files)
        if has_node:
            x64_nodes = [f for f in all_node_files if "x64" in f or "x86_64" in f or "linux" in f]
            native_binary_path = x64_nodes[0] if x64_nodes else all_node_files[0]

            _update_step(analysis, 50, "Running Ghidra Decompiler on Native Binary...")

            if not (os.path.exists(expected_ghidra_file) and os.path.getsize(expected_ghidra_file) > 0):
                try:
                    subprocess.run(
                        [ghidra_script, native_binary_path, package_name],
                        cwd=settings.BASE_DIR,
                        check=True,
                        timeout=600,
                    )
                except Exception as e:
                    print(f"[GHIDRA SKIPPED] Ghidra failed: {e}")
                    _update_step(analysis, 55, "Ghidra decompilation failed, proceeding without native symbols...")
        else:
            _update_step(analysis, 50, "No native binary found. Proceeding with WebAssembly/JavaScript...")

        if _is_cancelled(analysis):
            return f"Cross-language analysis for {package_name} was cancelled."

        if not has_bridges and not has_node:
            _update_step(
                analysis,
                60,
                "No native dependencies found. Running standard JavaScript call graph...",
                analysis_type="jelly",
            )
            subprocess.run(
                [jelly_script, package_name, version_param],
                cwd=settings.BASE_DIR,
                check=True,
                timeout=300,
            )

            if _is_cancelled(analysis):
                return f"Analysis for {package_name} was cancelled."

            _mark_completed(
                analysis,
                title="Analysis Complete",
                message=f"Analysis for {package_name} ({version_param}) completed successfully!",
                link=f"/analysis/{analysis.id}/",
            )
            return f"Analysis for {package_name} fell back silently to Jelly and completed."

        _update_step(analysis, 75, "Generating Cross-Language Polyglot Call Graph (Jelly)...")

        subprocess.run(
            [cross_script, package_name, version_param],
            cwd=settings.BASE_DIR,
            check=True,
            timeout=300,
        )

        if _is_cancelled(analysis):
            return f"Cross-language analysis for {package_name} was cancelled."

        _mark_completed(
            analysis,
            title="Cross-Language Analysis Complete",
            message=f"Your Cross-Language analysis for {package_name} ({version_param}) is complete!",
            link=f"/analysis/{analysis.id}/",
        )
        return f"Cross-Language analysis for {package_name} completed successfully."

    except Exception as e:
        _mark_failed(
            analysis,
            step_text=f"Analysis Failed: {str(e)}",
            title="Cross-Language Analysis Failed",
            message=f"Cross-language analysis for {package_name} ({version_param}) failed: {str(e)}",
        )
        return f"Analysis failed: {str(e)}"