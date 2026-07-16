(function () {
    'use strict';

    var toggle = document.getElementById('notifToggle');
    var dropdown = document.getElementById('notifDropdown');

    if (!toggle || !dropdown) return;

    // ── Hover effect on invite link (replaces onmouseover/onmouseout) ──
    var inviteLink = document.getElementById('notifInviteLink');
    if (inviteLink) {
        inviteLink.addEventListener('mouseenter', function () {
            this.style.background = 'var(--bg-hover)';
        });
        inviteLink.addEventListener('mouseleave', function () {
            this.style.background = '';
        });
    }

    // ── Toggle dropdown ──
    toggle.addEventListener('click', function (e) {
        e.stopPropagation();
        var isHidden = dropdown.hidden;
        dropdown.hidden = !isHidden;
        toggle.setAttribute('aria-expanded', isHidden ? 'true' : 'false');
    });

    // ── Close on outside click ──
    document.addEventListener('click', function (e) {
        if (!toggle.contains(e.target) && !dropdown.contains(e.target)) {
            dropdown.hidden = true;
            toggle.setAttribute('aria-expanded', 'false');
        }
    });

    // ── Close on Escape key ──
    document.addEventListener('keydown', function (e) {
        if (e.key === 'Escape' && !dropdown.hidden) {
            dropdown.hidden = true;
            toggle.setAttribute('aria-expanded', 'false');
            toggle.focus();
        }
    });

})();


// ── Delete project confirmation ──
const deleteBtn = document.getElementById('deleteProjectBtn');
const deleteForm = document.getElementById('deleteProjectForm');

if (deleteBtn && deleteForm) {
    deleteBtn.addEventListener('click', function () {
        if (window.confirm('Are you sure you want to delete this project? This cannot be undone.')) {
            deleteForm.submit();
        }
    });
}