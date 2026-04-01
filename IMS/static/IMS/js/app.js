(function () {
    const toggle = document.getElementById('themeToggle');
    const savedTheme = localStorage.getItem('theme') || 'dark';
    document.documentElement.setAttribute('data-theme', savedTheme);
    if (toggle) {
        toggle.checked = savedTheme === 'light';
        toggle.addEventListener('change', function () {
            const nextTheme = this.checked ? 'light' : 'dark';
            document.documentElement.setAttribute('data-theme', nextTheme);
            localStorage.setItem('theme', nextTheme);
        });
    }

    document.addEventListener('click', function (event) {
        const closeButton = event.target.closest('[data-close-pane]');
        if (!closeButton) return;
        const paneId = closeButton.getAttribute('data-close-pane');
        const pane = document.getElementById(paneId);
        if (pane) pane.classList.remove('open');
    });
})();
