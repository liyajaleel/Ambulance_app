document.addEventListener('DOMContentLoaded', () => {
    // Mobile menu toggle
    const menuToggle = document.querySelector('.mobile-menu-toggle');
    const navLinks = document.querySelector('.nav-links');

    if (menuToggle && navLinks) {
        menuToggle.addEventListener('click', () => {
            navLinks.style.display = navLinks.style.display === 'flex' ? 'none' : 'flex';
            navLinks.style.flexDirection = 'column';
            navLinks.style.position = 'absolute';
            navLinks.style.top = '100%';
            navLinks.style.left = '0';
            navLinks.style.width = '100%';
            navLinks.style.background = 'white';
            navLinks.style.padding = '20px';
            navLinks.style.boxShadow = '0 10px 15px -3px rgba(0,0,0,0.1)';
            navLinks.style.zIndex = '99';
        });
    }

    // Auto-hide flash messages after 5 seconds
    const flashMessages = document.querySelectorAll('.alert');
    flashMessages.forEach(msg => {
        setTimeout(() => {
            msg.style.opacity = '0';
            setTimeout(() => {
                msg.style.display = 'none';
            }, 300);
        }, 5000);
        
        // Add transition for opacity
        msg.style.transition = 'opacity 0.3s ease';
    });

    // Form client-side validation enhancement
    const bookingForm = document.getElementById('bookingForm');
    if (bookingForm) {
        bookingForm.addEventListener('submit', (e) => {
            const selects = bookingForm.querySelectorAll('select[required]');
            let isValid = true;
            
            selects.forEach(select => {
                if (!select.value) {
                    isValid = false;
                    select.style.borderColor = 'var(--danger)';
                } else {
                    select.style.borderColor = '';
                }
            });

            if (!isValid) {
                e.preventDefault();
                alert('Please select all required fields from the dropdowns.');
            } else {
                const btn = bookingForm.querySelector('.btn-submit');
                if (btn) {
                    btn.innerHTML = '<span class="status-dot pulsing" style="display:inline-block; margin-right:8px;"></span> Processing...';
                    btn.style.pointerEvents = 'none';
                    btn.style.opacity = '0.8';
                }
            }
        });
    }
});
