'use strict';

const launcher = document.querySelector('.auggie-apps');
if (launcher) {
  const trigger = launcher.querySelector('summary');
  trigger.addEventListener('keydown', (event) => {
    if (event.key === 'ArrowDown') {
      event.preventDefault();
      launcher.open = true;
      launcher.querySelector('.auggie-apps-panel a')?.focus();
    }
  });
  document.addEventListener('keydown', (event) => {
    if (event.key === 'Escape' && launcher.open && launcher.contains(document.activeElement)) {
      event.preventDefault();
      launcher.open = false;
      trigger.focus();
    }
  });
  document.addEventListener('click', (event) => {
    if (launcher.open && !launcher.contains(event.target)) launcher.open = false;
  });
  launcher.addEventListener('focusout', (event) => {
    if (launcher.open && event.relatedTarget && !launcher.contains(event.relatedTarget)) launcher.open = false;
  });
}
