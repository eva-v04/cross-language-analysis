document.addEventListener('DOMContentLoaded', () => {
    // Theme Management
    const body = document.body;
    const themeBtn = document.getElementById('theme-toggle');
    const themeIcon = themeBtn ? themeBtn.querySelector('i') : null;

    if (localStorage.getItem('theme') === 'light') {
        body.classList.add('light-mode');
        if (themeIcon) themeIcon.classList.replace('fa-moon', 'fa-sun');
    }

    if (themeBtn) {
        themeBtn.addEventListener('click', () => {
            body.classList.toggle('light-mode');
            const isLight = body.classList.contains('light-mode');

            if (themeIcon) {
                themeIcon.classList.replace(
                    isLight ? 'fa-moon' : 'fa-sun',
                    isLight ? 'fa-sun' : 'fa-moon'
                );
            }
            localStorage.setItem('theme', isLight ? 'light' : 'dark');
        });
    }

    // fetch NPM package versions 
    const packageInput = document.querySelector('input[name="package_name"]');
    const versionSelect = document.getElementById('version_select');
    let timeout = null;

    if (packageInput && versionSelect) {
        packageInput.addEventListener('input', function () {
            clearTimeout(timeout);
            const packageName = this.value.trim();

            if (packageName.length > 2) {
                timeout = setTimeout(() => {
                    versionSelect.innerHTML = '<option value="">Loading versions...</option>';
                    fetch(`/ajax/get-versions/?package_name=${encodeURIComponent(packageName)}`)
                        .then(response => response.json())
                        .then(data => {
                            versionSelect.innerHTML = '';
                            if (data.versions && data.versions.length > 0) {
                                data.versions.forEach(ver => {
                                    versionSelect.add(new Option(ver, ver));
                                });
                            } else {
                                versionSelect.innerHTML = '<option value="latest" style="color: #333;">Latest</option>';
                            }
                        })
                        .catch(() => {
                            versionSelect.innerHTML = '<option value="latest" style="color: #333;">Connection Error</option>';
                        });
                }, 500);
            }
        });
    }
});


function setupAnalysisForm(formId, endpointUrl) {
    const form = document.getElementById(formId);
    if (!form) return;

    form.addEventListener('submit', function (e) {
        e.preventDefault();
        const formData = new FormData(this);
        const loadingDiv = document.getElementById('loading');
        const submitBtn = document.getElementById('submitBtn');

        if (loadingDiv) loadingDiv.style.display = 'block';
        this.style.opacity = '0.5';
        if (submitBtn) submitBtn.disabled = true;

        fetch(endpointUrl, {
            method: 'POST',
            body: formData,
            headers: {
                'X-CSRFToken': document.querySelector('[name=csrfmiddlewaretoken]').value
            }
        })
        .then(response => response.json())
        .then(data => {
            if (data.status === 'success') {
                if (loadingDiv) {
                    loadingDiv.innerHTML = "<p class='text-success'>✅ Analysis completed! Redirecting to history...</p>";
                }
                setTimeout(() => { window.location.href = '/analyses'; }, 2000);
            } else {
                alert('Error: ' + (data.message || 'Failed to start analysis'));
                if (loadingDiv) loadingDiv.style.display = 'none';
                this.style.opacity = '1';
                if (submitBtn) submitBtn.disabled = false;
            }
        })
        .catch(error => {
            console.error('Error:', error);
            alert('An error occurred while starting the analysis. Please try again.');
            if (loadingDiv) loadingDiv.style.display = 'none';
            this.style.opacity = '1';
            if (submitBtn) submitBtn.disabled = false;
        });
    });
}