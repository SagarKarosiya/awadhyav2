
/* ==========================================
   AWADHYA — FRONTEND INTERACTION SYSTEM
   ========================================== */

(() => {
  'use strict';

  document.addEventListener('DOMContentLoaded', () => {

    /* ======================================
       1. MOBILE NAVIGATION
       ====================================== */

    const toggle = document.querySelector('.menu-toggle');
    const nav = document.querySelector('.nav');

    if (toggle && nav) {

      const closeMenu = () => {
        nav.classList.remove('open');
        toggle.classList.remove('active');
        toggle.setAttribute('aria-expanded', 'false');
        toggle.textContent = '☰';
      };

      const openMenu = () => {
        nav.classList.add('open');
        toggle.classList.add('active');
        toggle.setAttribute('aria-expanded', 'true');
        toggle.textContent = '×';
      };

      toggle.setAttribute('aria-expanded', 'false');

      if (nav.id) {
        toggle.setAttribute('aria-controls', nav.id);
      }

      toggle.addEventListener('click', () => {
        nav.classList.contains('open')
          ? closeMenu()
          : openMenu();
      });

      // Close after clicking a navigation link
      nav.querySelectorAll('a').forEach(link => {
        link.addEventListener('click', closeMenu);
      });

      // Close with Escape key
      document.addEventListener('keydown', event => {
        if (event.key === 'Escape' && nav.classList.contains('open')) {
          closeMenu();
          toggle.focus();
        }
      });

      // Close when clicking outside navigation
      document.addEventListener('click', event => {
        if (
          nav.classList.contains('open') &&
          !nav.contains(event.target) &&
          !toggle.contains(event.target)
        ) {
          closeMenu();
        }
      });

    }


    /* ======================================
       2. SCROLL REVEAL ANIMATIONS
       ====================================== */

    const revealSelector =
      '.section, .division-card, .page-hero';

    const revealTargets = document.querySelectorAll(revealSelector);

    const reducedMotion = window.matchMedia(
      '(prefers-reduced-motion: reduce)'
    ).matches;

    if (reducedMotion || !('IntersectionObserver' in window)) {

      revealTargets.forEach(element => {
        element.classList.add('in-view');
      });

    } else {

      const observer = new IntersectionObserver(entries => {

        entries.forEach(entry => {

          if (entry.isIntersecting) {

            entry.target.classList.add('in-view');

            observer.unobserve(entry.target);

          }

        });

      }, {
        threshold: 0.08,
        rootMargin: '0px 0px -40px 0px'
      });

      revealTargets.forEach(element => {
        observer.observe(element);
      });

      // Observe elements added dynamically
      window.awadhyaObserve = element => {
        if (element && element.matches(revealSelector)) {
          observer.observe(element);
        }
      };

    }


    /* ======================================
       3. SMOOTH ANCHOR NAVIGATION
       ====================================== */

    document.querySelectorAll('a[href^="#"]').forEach(link => {

      link.addEventListener('click', event => {

        const targetId = link.getAttribute('href');

        if (!targetId || targetId === '#') return;

        const target = document.querySelector(targetId);

        if (!target) return;

        event.preventDefault();

        target.scrollIntoView({
          behavior: reducedMotion ? 'instant' : 'smooth',
          block: 'start'
        });

      });

    });


    /* ======================================
       4. CURRENT YEAR AUTO UPDATE
       ====================================== */

    document.querySelectorAll('[data-current-year]').forEach(element => {
      element.textContent = new Date().getFullYear();
    });


    /* ======================================
       5. INITIALIZATION
       ====================================== */

    document.documentElement.classList.add('js-ready');

    console.log('AWADHYA | Frontend initialized.');

  });

})();
