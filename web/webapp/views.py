import json
import os
import re
import urllib.parse
from datetime import timedelta

import requests
from django.conf import settings
from django.core.cache import cache
from django.http import HttpResponse, JsonResponse
from django.shortcuts import redirect, render
from django.utils import timezone

from .cross_statistics import generate_cross_language_stats, get_cross_reachability_barchart
from .forms import AnalysisForm, LoginForm, SignupForm
from .models import Analyses, Notification, User
from .statistics import generate_full_stats, get_matplotlib_bar_graph, get_matplotlib_graph
from .tasks import run_cross_language_analysis, run_gasket_analysis, run_jelly_analysis


# Internal Helpers
def get_current_user(request):
    user_id = request.session.get('user_id')
    if user_id:
        user = User.objects.filter(id=user_id).first()
        if user:
            return user
    return {'username': 'Guest'}


def _get_authenticated_user(request):
    user_id = request.session.get('user_id')
    return User.objects.filter(id=user_id).first() if user_id else None


def _attach_guest_analysis(request, analysis_id):
    if not request.session.session_key:
        request.session.create()
    guest_history = request.session.get('guest_analyses', [])
    guest_history.append(analysis_id)
    request.session['guest_analyses'] = guest_history
    request.session.modified = True
    request.session.save()


def _is_valid_package_input(package, version):
    pkg_ok = bool(re.match(r'^(@[a-zA-Z0-9_.-]+/)?[a-zA-Z0-9_.-]+$', package))
    ver_ok = bool(re.match(r'^[a-zA-Z0-9_.-]+$', version))
    return pkg_ok and ver_ok


def _has_valid_disk_artifact(package, version, analysis_type):
    if analysis_type == 'gasket':
        path = os.path.join(settings.BASE_DIR, 'static', f'gasket_analysis_{package}_{version}', f'bridges_{package}.json')
        if not (os.path.exists(path) and os.path.getsize(path) > 0):
            return False
        try:
            with open(path, 'r', encoding='utf-8') as f:
                data = json.load(f)
                return bool(data.get('bridges'))
        except Exception:
            return False

    folder_prefix = 'analysis' if analysis_type == 'jelly' else 'cross_analysis'
    path = os.path.join(settings.BASE_DIR, 'static', f'{folder_prefix}_{package}_{version}', f'{package}.json')
    return os.path.exists(path) and os.path.getsize(path) > 0


def _start_analysis_ajax(request, analysis_type, task_fn, start_step_msg):
    if request.method != 'POST':
        return JsonResponse({'status': 'error', 'message': 'Invalid request method.'}, status=405)

    package = request.POST.get('package_name', '').strip()
    version = request.POST.get('version', '').strip() or 'latest'

    if not package:
        return JsonResponse({'status': 'error', 'message': 'Package name is required.'}, status=400)
    if not _is_valid_package_input(package, version):
        return JsonResponse({'status': 'error', 'message': 'Invalid package name or version.'}, status=400)

    current_user = _get_authenticated_user(request)

    existing = Analyses.objects.filter(
        package_name=package,
        package_version=version,
        analysis_type=analysis_type,
        status='completed'
    ).first()

    if existing:
        if _has_valid_disk_artifact(package, version, analysis_type):
            cached_record = Analyses.objects.create(
                package_name=package,
                package_version=version,
                user=current_user,
                analysis_type=analysis_type,
                status='completed',
                progress=100,
                current_step='Completed (from cache)'
            )
            if not current_user:
                _attach_guest_analysis(request, cached_record.id)
            return JsonResponse({'status': 'success', 'message': 'Found in cache!', 'redirect': True})

        Analyses.objects.filter(
            package_name=package,
            package_version=version,
            analysis_type=analysis_type
        ).delete()

    running = Analyses.objects.filter(
        package_name=package,
        package_version=version,
        analysis_type=analysis_type,
        status='running'
    ).first()
    if running:
        return JsonResponse({'status': 'success', 'message': 'Analysis is already running!', 'analysis_id': running.id})

    new_analysis = Analyses.objects.create(
        package_name=package,
        package_version=version,
        user=current_user,
        analysis_type=analysis_type,
        status='running',
        progress=5,
        current_step=start_step_msg
    )
    if not current_user:
        _attach_guest_analysis(request, new_analysis.id)

    task_fn.enqueue(package, version, analysis_id=new_analysis.id)
    return JsonResponse({'status': 'success', 'analysis_id': new_analysis.id})


# Pages & Auth Views
def homepage(request):
    return render(request, 'homepage.html')


def workspace(request):
    return render(request, 'workspace.html', {'user': get_current_user(request)})


def callgraph(request):
    form = AnalysisForm(request.POST or None)
    return render(request, 'callgraph.html', {'form': form, 'user': get_current_user(request)})


def gasket(request):
    form = AnalysisForm(request.POST or None)
    return render(request, 'gasket.html', {'form': form, 'user': get_current_user(request)})


def cross_language(request):
    form = AnalysisForm()
    return render(request, 'cross_language.html', {'form': form, 'user': get_current_user(request)})


def signup(request):
    error_message = None
    if request.method == 'POST':
        form = SignupForm(request.POST)
        if form.is_valid():
            username = form.cleaned_data['username'].strip()
            email = form.cleaned_data['email'].strip()
            password = form.cleaned_data['password']

            if User.objects.filter(username=username).exists():
                error_message = f"The username '{username}' is already taken. Please choose a different one."
            else:
                new_user = User.objects.create(username=username, email=email, password=password)
                request.session['user_id'] = new_user.id
                return redirect('workspace')
    else:
        form = SignupForm()

    return render(request, 'signup.html', {'form': form, 'error_message': error_message})


def login_view(request):
    error_message = None
    if request.method == 'POST':
        form = LoginForm(request.POST)
        if form.is_valid():
            username = form.cleaned_data['username']
            password = form.cleaned_data['password']
            try:
                user = User.objects.get(username=username, password=password)
                request.session['user_id'] = user.id
                return redirect('workspace')
            except User.DoesNotExist:
                error_message = "Invalid username or password."
    else:
        form = LoginForm()
    return render(request, 'login.html', {'form': form, 'error_message': error_message})


def myacc(request):
    return render(request, 'myaccount.html', {'user': _get_authenticated_user(request)})


def logout_view(request):
    request.session.pop('user_id', None)
    return redirect('homepage')


# Analysis Execution AJAX Endpoints
def start_jelly_ajax(request):
    return _start_analysis_ajax(request, 'jelly', run_jelly_analysis, 'Starting Jelly Analysis...')


def start_gasket_ajax(request):
    return _start_analysis_ajax(request, 'gasket', run_gasket_analysis, 'Starting Gasket Analysis...')


def start_cross_language_ajax(request):
    return _start_analysis_ajax(request, 'cross_language', run_cross_language_analysis, 'Starting Cross-Language Analysis...')


# Results, History & Statistics Views
def analyses(request):
    current_user = get_current_user(request)
    if isinstance(current_user, User):
        user_analyses = Analyses.objects.filter(user=current_user).order_by('-date')
    else:
        guest_ids = request.session.get('guest_analyses', [])
        user_analyses = Analyses.objects.filter(id__in=guest_ids).order_by('-date')

    return render(request, 'analyses.html', {'analyses': user_analyses, 'user': current_user})


def analysis_detail(request, analysis_id):
    analysis = Analyses.objects.filter(id=analysis_id).first()
    if not analysis:
        return redirect('analyses')

    route_map = {
        'gasket': 'gasket_results',
        'jelly': 'results',
        'cross_language': 'cross_language_results',
    }
    target = route_map.get(analysis.analysis_type)
    return redirect(target, analysis_id=analysis.id) if target else redirect('analyses')


def results(request, analysis_id):
    analysis = Analyses.objects.filter(id=analysis_id).first()
    if not analysis:
        return HttpResponse("Analysis not found.", status=404)

    pkg, version = analysis.package_name, analysis.package_version
    return render(request, 'results.html', {
        'package_name': pkg,
        'package_version': version,
        'graph_url': f"/static/analysis_{pkg}_{version}/{pkg}.html",
        'json_url': f"/static/analysis_{pkg}_{version}/{pkg}.json",
        'date': analysis.date,
        'analysis_id': analysis.id,
        'analysis_type': analysis.analysis_type,
    })


def cross_language_results(request, analysis_id):
    analysis = Analyses.objects.filter(id=analysis_id).first()
    if not analysis:
        return HttpResponse("Analysis not found.", status=404)

    pkg, version = analysis.package_name, analysis.package_version
    return render(request, 'results.html', {
        'package_name': pkg,
        'package_version': version,
        'graph_url': f"/static/cross_analysis_{pkg}_{version}/{pkg}.html",
        'json_url': f"/static/cross_analysis_{pkg}_{version}/{pkg}.json",
        'date': analysis.date,
        'analysis_id': analysis.id,
        'analysis_type': analysis.analysis_type,
    })


def gasket_results(request, analysis_id):
    analysis = Analyses.objects.filter(id=analysis_id).first()
    if not analysis:
        return HttpResponse("Analysis not found.", status=404)

    pkg, version = analysis.package_name, analysis.package_version
    file_path = os.path.join(settings.BASE_DIR, 'static', f'gasket_analysis_{pkg}_{version}', f'bridges_{pkg}.json')
    json_url = f"/static/gasket_analysis_{pkg}_{version}/bridges_{pkg}.json"

    context = {
        'package_name': pkg,
        'package_version': version,
        'bridges': None,
        'objects_examined': 0,
        'callable_objects': 0,
        'foreign_callable_objects': 0,
        'duration_sec': 0,
        'count': 0,
        'modules': [],
        'jump_libs': [],
        'json_url': json_url,
        'analysis_id': analysis.id,
        'date': analysis.date,
    }

    try:
        with open(file_path, 'r', encoding='utf-8') as f:
            fulldata = json.load(f)
            bridges = fulldata.get('bridges', [])
            for bridge in bridges:
                bridge['display_lib'] = bridge.get('library', 'Unknown').split('/')[-1]

            context.update({
                'bridges': bridges,
                'objects_examined': fulldata.get('objects_examined', 0),
                'callable_objects': fulldata.get('callable_objects', 0),
                'foreign_callable_objects': fulldata.get('foreign_callable_objects', 0),
                'duration_sec': fulldata.get('duration_sec', 0),
                'count': fulldata.get('count', 0),
                'modules': fulldata.get('modules', []),
                'jump_libs': fulldata.get('jump_libs', []),
            })
    except (FileNotFoundError, json.JSONDecodeError):
        pass

    return render(request, 'results_gasket.html', context)


def download_results(request, analysis_id):
    analysis = Analyses.objects.filter(id=analysis_id).first()
    if not analysis:
        return HttpResponse("Analysis not found.", status=404)

    pkg, version = analysis.package_name, analysis.package_version
    file_path = os.path.join(settings.BASE_DIR, 'static', f'analysis_{pkg}_{version}', f'{pkg}.html')

    if not os.path.exists(file_path):
        return HttpResponse("File not found.", status=404)

    with open(file_path, 'rb') as f:
        response = HttpResponse(f.read(), content_type='text/html')
        response['Content-Disposition'] = f'attachment; filename="{pkg}_callgraph.html"'
        return response


def statistics(request, analysis_id):
    analysis = Analyses.objects.filter(id=analysis_id).first()
    if not analysis:
        return HttpResponse("Analysis not found.", status=404)

    if analysis.analysis_type == 'cross_language':
        return redirect('cross_statistics', analysis_id=analysis.id)

    pkg, version = analysis.package_name, analysis.package_version
    stats_data = generate_full_stats(pkg, version) or {}

    stats_f = stats_data.get('function_stats', {})
    stats_fi = stats_data.get('file_stats', {})
    stats_p = stats_data.get('package_stats', {})

    return render(request, 'statistics.html', {
        'stats': stats_data,
        'package_name': pkg,
        'package_version': version,
        'analysis_id': analysis_id,
        'chart_functions': get_matplotlib_graph(stats_f.get('reachable_functions', 0), stats_f.get('total_functions', 0)),
        'chart_files': get_matplotlib_graph(stats_fi.get('reachable_files', 0), stats_fi.get('total_files', 0)),
        'chart_packages': get_matplotlib_graph(stats_p.get('reachable_packages', 0), stats_p.get('total_packages', 0)),
        'bar_functions': get_matplotlib_bar_graph(stats_f.get('reachable_functions', 0), stats_f.get('total_functions', 0)),
        'bar_files': get_matplotlib_bar_graph(stats_fi.get('reachable_files', 0), stats_fi.get('total_files', 0)),
        'bar_packages': get_matplotlib_bar_graph(stats_p.get('reachable_packages', 0), stats_p.get('total_packages', 0)),
    })


def cross_statistics(request, analysis_id):
    analysis = Analyses.objects.filter(id=analysis_id).first()
    if not analysis:
        return HttpResponse("Analysis not found.", status=404)

    pkg, version = analysis.package_name, analysis.package_version
    stats_data = generate_cross_language_stats(pkg, version) or {}
    chart_cross = get_cross_reachability_barchart(stats_data) if stats_data else ""

    return render(request, 'statistics_cross.html', {
        'stats': stats_data,
        'package_name': pkg,
        'package_version': version,
        'analysis_id': analysis_id,
        'chart_cross': chart_cross,
        'date': analysis.date,
    })


def download_cross_statistics_json(request, analysis_id):
    analysis = Analyses.objects.filter(id=analysis_id).first()
    if not analysis:
        return HttpResponse("Analysis not found.", status=404)

    pkg, version = analysis.package_name, analysis.package_version
    stats_data = generate_cross_language_stats(pkg, version)
    if not stats_data:
        return HttpResponse("Statistics data not found.", status=404)

    response = HttpResponse(
        json.dumps(stats_data, indent=2, ensure_ascii=False),
        content_type='application/json; charset=utf-8'
    )
    response['Content-Disposition'] = f'attachment; filename="{pkg}_{version}_statistics.json"'
    return response


# Notifications & Task Polling AJAX Endpoints
def get_package_versions(request):
    package_name = request.GET.get('package_name', '').strip()
    if not package_name:
        return JsonResponse({'versions': []})

    cache_key = f"npm_versions_{package_name}"
    cached_versions = cache.get(cache_key)
    if cached_versions is not None:
        return JsonResponse({'versions': cached_versions})

    safe_pkg_name = urllib.parse.quote(package_name, safe='@')
    url = f"https://registry.npmjs.org/{safe_pkg_name}"

    try:
        response = requests.get(url, timeout=5)
        if response.status_code == 200:
            versions = list(response.json().get('versions', {}).keys())[::-1]
            cache.set(cache_key, versions, timeout=3600)
            return JsonResponse({'versions': versions})
    except requests.RequestException as e:
        print(f"Error fetching versions: {e}")

    return JsonResponse({'versions': []})


def check_notifications(request):
    user_id = request.session.get('user_id')
    if user_id:
        new_notifications = Notification.objects.filter(user_id=user_id, is_read=False)
    else:
        guest_ids = request.session.get('guest_analyses', [])
        if not guest_ids:
            return JsonResponse({'notifications': []})
        new_notifications = Notification.objects.filter(
            analysis_id__in=guest_ids,
            user__isnull=True,
            is_read=False
        )

    data = [{'id': n.id, 'title': n.title, 'message': n.message} for n in new_notifications]
    new_notifications.update(is_read=True)
    return JsonResponse({'notifications': data})


def notifications(request):
    current_user = get_current_user(request)
    if isinstance(current_user, User):
        user_notifications = Notification.objects.filter(user=current_user).order_by('-created_at')
    else:
        guest_ids = request.session.get('guest_analyses', [])
        user_notifications = Notification.objects.filter(analysis_id__in=guest_ids).order_by('-created_at')

    user_notifications.filter(is_read=False).update(is_read=True)
    return render(request, 'notifications.html', {'notifications': user_notifications, 'user': current_user})


def get_user_notifications_ajax(request):
    user_id = request.session.get('user_id')
    guest_ids = request.session.get('guest_analyses', [])

    if user_id:
        notifs = Notification.objects.filter(user_id=user_id).order_by('-created_at')
    elif guest_ids:
        notifs = Notification.objects.filter(analysis_id__in=guest_ids).order_by('-created_at')
    else:
        notifs = Notification.objects.none()

    data = [
        {
            'id': n.id,
            'title': n.title,
            'message': n.message,
            'link': getattr(n, 'link', None) or '#',
            'created_at': n.created_at.strftime("%d/%m/%Y %H:%M") if getattr(n, 'created_at', None) else "",
            'is_read': n.is_read,
        }
        for n in notifs
    ]
    notifs.filter(is_read=False).update(is_read=True)
    return JsonResponse({'notifications': data})


def get_active_analyses_status(request):
    user_id = request.session.get('user_id')
    guest_ids = request.session.get('guest_analyses', [])

    if user_id:
        running_analyses = Analyses.objects.filter(user_id=user_id, status='running')
    elif guest_ids:
        running_analyses = Analyses.objects.filter(id__in=guest_ids, status='running')
    else:
        recent_cutoff = timezone.now() - timedelta(minutes=10)
        running_analyses = Analyses.objects.filter(user__isnull=True, status='running', date__gte=recent_cutoff)

    data = [
        {
            'id': a.id,
            'package_name': a.package_name,
            'version': a.package_version,
            'analysis_type': a.analysis_type.upper(),
            'progress': a.progress,
            'current_step': a.current_step,
        }
        for a in running_analyses
    ]
    return JsonResponse({'active_analyses': data})


def cancel_analysis_ajax(request):
    if request.method != 'POST':
        return JsonResponse({'status': 'error', 'message': 'Invalid request method.'}, status=400)

    analysis_id = request.POST.get('analysis_id')
    user_id = request.session.get('user_id')
    guest_ids = request.session.get('guest_analyses', [])

    analysis = Analyses.objects.filter(id=analysis_id, status='running').first()
    if not analysis:
        return JsonResponse({'status': 'error', 'message': 'Active analysis not found.'}, status=404)

    has_permission = (
        (user_id and analysis.user_id == user_id)
        or (not user_id and analysis.id in guest_ids)
        or analysis.user is None
    )
    if not has_permission:
        return JsonResponse({'status': 'error', 'message': 'Permission denied.'}, status=403)

    analysis.status = 'cancelled'
    analysis.current_step = 'Cancelled by user'
    analysis.save()

    Notification.objects.create(
        user=analysis.user,
        analysis=analysis,
        title="Analysis Cancelled",
        message=f"Analysis for {analysis.package_name} ({analysis.package_version}) was cancelled by the user.",
        link="/analyses/",
    )
    return JsonResponse({'status': 'success', 'message': 'Analysis cancelled successfully.'})