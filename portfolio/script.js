/* ===== THEME TOGGLE ===== */
// Persists via JS variable (not localStorage as specified)
let isDarkMode = true;

function initTheme() {
  document.documentElement.setAttribute('data-theme', 'dark');
}

function toggleTheme() {
  isDarkMode = !isDarkMode;
  document.documentElement.setAttribute('data-theme', isDarkMode ? 'dark' : 'light');
}

/* ===== MOBILE NAV / HAMBURGER ===== */
function initMobileNav() {
  const hamburger = document.getElementById('hamburger');
  const nav = document.getElementById('nav-menu');
  const overlay = document.getElementById('overlay');
  const navLinks = nav.querySelectorAll('.nav__link');

  function openNav() {
    nav.classList.add('nav--open');
    hamburger.classList.add('hamburger--active');
    overlay.classList.add('overlay--active');
    hamburger.setAttribute('aria-expanded', 'true');
    document.body.style.overflow = 'hidden';
  }

  function closeNav() {
    nav.classList.remove('nav--open');
    hamburger.classList.remove('hamburger--active');
    overlay.classList.remove('overlay--active');
    hamburger.setAttribute('aria-expanded', 'false');
    document.body.style.overflow = '';
  }

  hamburger.addEventListener('click', () => {
    const isOpen = nav.classList.contains('nav--open');
    isOpen ? closeNav() : openNav();
  });

  overlay.addEventListener('click', closeNav);

  navLinks.forEach((link) => {
    link.addEventListener('click', closeNav);
  });

  document.addEventListener('keydown', (e) => {
    if (e.key === 'Escape' && nav.classList.contains('nav--open')) {
      closeNav();
    }
  });
}

/* ===== STICKY HEADER ===== */
function initStickyHeader() {
  const header = document.getElementById('header');
  let ticking = false;

  function handleScroll() {
    if (!ticking) {
      window.requestAnimationFrame(() => {
        header.classList.toggle('header--scrolled', window.scrollY > 50);
        ticking = false;
      });
      ticking = true;
    }
  }

  window.addEventListener('scroll', handleScroll, { passive: true });
  handleScroll();
}

/* ===== SCROLL REVEAL (IntersectionObserver) ===== */
function initScrollReveal() {
  const elements = document.querySelectorAll('.section__title, .about__grid, .project-card, .contact__form');

  elements.forEach((el) => el.classList.add('reveal'));

  const observer = new IntersectionObserver(
    (entries) => {
      entries.forEach((entry) => {
        if (entry.isIntersecting) {
          entry.target.classList.add('reveal--visible');
          observer.unobserve(entry.target);
        }
      });
    },
    { threshold: 0.15, rootMargin: '0px 0px -40px 0px' }
  );

  elements.forEach((el) => observer.observe(el));
}

/* ===== CONTACT FORM VALIDATION ===== */
function initContactForm() {
  const form = document.getElementById('contact-form');
  const nameInput = document.getElementById('name');
  const emailInput = document.getElementById('email');
  const messageInput = document.getElementById('message');
  const nameError = document.getElementById('name-error');
  const emailError = document.getElementById('email-error');
  const messageError = document.getElementById('message-error');

  function showError(input, errorEl, message) {
    input.classList.add('form-input--error');
    errorEl.textContent = message;
  }

  function clearError(input, errorEl) {
    input.classList.remove('form-input--error');
    errorEl.textContent = '';
  }

  function validateName() {
    const val = nameInput.value.trim();
    if (!val) {
      showError(nameInput, nameError, 'Name is required.');
      return false;
    }
    if (val.length < 2) {
      showError(nameInput, nameError, 'Name must be at least 2 characters.');
      return false;
    }
    clearError(nameInput, nameError);
    return true;
  }

  function validateEmail() {
    const val = emailInput.value.trim();
    if (!val) {
      showError(emailInput, emailError, 'Email is required.');
      return false;
    }
    const emailRegex = /^[^\s@]+@[^\s@]+\.[^\s@]+$/;
    if (!emailRegex.test(val)) {
      showError(emailInput, emailError, 'Please enter a valid email address.');
      return false;
    }
    clearError(emailInput, emailError);
    return true;
  }

  function validateMessage() {
    const val = messageInput.value.trim();
    if (!val) {
      showError(messageInput, messageError, 'Message is required.');
      return false;
    }
    if (val.length < 10) {
      showError(messageInput, messageError, 'Message must be at least 10 characters.');
      return false;
    }
    clearError(messageInput, messageError);
    return true;
  }

  nameInput.addEventListener('blur', validateName);
  emailInput.addEventListener('blur', validateEmail);
  messageInput.addEventListener('blur', validateMessage);

  nameInput.addEventListener('input', () => {
    if (nameInput.classList.contains('form-input--error')) validateName();
  });
  emailInput.addEventListener('input', () => {
    if (emailInput.classList.contains('form-input--error')) validateEmail();
  });
  messageInput.addEventListener('input', () => {
    if (messageInput.classList.contains('form-input--error')) validateMessage();
  });

  form.addEventListener('submit', (e) => {
    e.preventDefault();

    const isNameValid = validateName();
    const isEmailValid = validateEmail();
    const isMessageValid = validateMessage();

    if (isNameValid && isEmailValid && isMessageValid) {
      const formData = {
        name: nameInput.value.trim(),
        email: emailInput.value.trim(),
        message: messageInput.value.trim(),
      };

      console.log('Form submitted:', formData);

      showToast('Message sent successfully! I\'ll get back to you soon.');
      form.reset();
      [nameInput, emailInput, messageInput].forEach((inp) =>
        inp.classList.remove('form-input--error')
      );
    }
  });
}

/* ===== TOAST ===== */
function showToast(message) {
  const toast = document.getElementById('toast');
  const toastMessage = document.getElementById('toast-message');

  toastMessage.textContent = message;
  toast.hidden = false;

  // Force reflow to ensure transition plays
  void toast.offsetWidth;

  toast.classList.add('toast--visible');

  setTimeout(() => {
    toast.classList.remove('toast--visible');
    toast.addEventListener(
      'transitionend',
      () => {
        toast.hidden = true;
      },
      { once: true }
    );
  }, 3000);
}

/* ===== FOOTER YEAR ===== */
function setFooterYear() {
  document.getElementById('year').textContent = new Date().getFullYear();
}

/* ===== THEME TOGGLE EVENT ===== */
function initThemeToggle() {
  document.getElementById('theme-toggle').addEventListener('click', toggleTheme);
}

/* ===== INIT ===== */
document.addEventListener('DOMContentLoaded', () => {
  initTheme();
  initThemeToggle();
  initMobileNav();
  initStickyHeader();
  initScrollReveal();
  initContactForm();
  setFooterYear();
});
