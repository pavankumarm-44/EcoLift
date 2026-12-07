document.addEventListener("DOMContentLoaded", () => {
  document.querySelectorAll(".flash").forEach((el) => {
    window.setTimeout(() => { el.classList.add("fade-out"); }, 5500);
  });
  const dateInput = document.querySelector('input[name="pickup_date"]');
  if (dateInput && !dateInput.value) dateInput.value = dateInput.min;
});
