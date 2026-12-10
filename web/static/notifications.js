let previousCount = -1;

function checkNotifications() {
    fetch('/check-notifications/') 
        .then(res => res.json())
        .then(data => {
            if (data.notifications && data.notifications.length > 0) {
                data.notifications.forEach(notif => {
                    showToast(notif.title, notif.message);
                });
                
                updateBadgeManually(data.notifications.length);
            }
        })
        .catch(err => console.error("Error fetching notifications:", err));
}

function showToast(title, message) {
    const toast = document.createElement('div');
    toast.className = 'notification-toast';
    
    toast.innerHTML = `
        <div onclick="window.location.href='/notifications/'" style="cursor:pointer;">
            <strong style="color: #00d2ff;">${title}</strong><br>
            <span style="font-size: 0.9rem;">${message}</span>
        </div>
    `;
    
    document.body.appendChild(toast);
    
    setTimeout(() => toast.classList.add('show'), 100);
    
    setTimeout(() => {
        toast.classList.remove('show');
        setTimeout(() => toast.remove(), 500);
    }, 6000);
}

function updateBadgeManually(count) {
    const badge = document.getElementById('notification-badge');
    if (badge && count > 0) {
        badge.innerText = count;
        badge.style.display = 'block';
    }
}

setInterval(checkNotifications, 5000);
document.addEventListener('DOMContentLoaded', checkNotifications);