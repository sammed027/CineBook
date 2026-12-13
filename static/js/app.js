document.addEventListener("DOMContentLoaded", () => {
  const form = document.getElementById("booking-form");
  if (!form) return;
  const boxes = [...form.querySelectorAll('input[name="seat_ids"]')];
  const count = document.getElementById("selected-count");
  const names = document.getElementById("selected-names");
  const total = document.getElementById("total-price");
  const button = document.getElementById("confirm-booking");
  function update() {
    const selected = boxes.filter(b => b.checked);
    const amount = selected.reduce((sum,b) => sum + Number(b.dataset.price), 0);
    count.textContent = `${selected.length} seat${selected.length===1?"":"s"}`;
    names.textContent = selected.map(b => b.nextElementSibling.title.split(" · ")[0]).join(", ");
    total.textContent = "₹" + amount.toFixed(2);
    button.disabled = selected.length === 0;
  }
  boxes.forEach(b => b.addEventListener("change", () => {
    b.nextElementSibling.classList.toggle("selected", b.checked);
    update();
  }));
  update();
});
