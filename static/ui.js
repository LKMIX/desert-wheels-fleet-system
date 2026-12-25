document.addEventListener("DOMContentLoaded", () => {
  const toggle = document.getElementById("nav-toggle");
  const sidebar = document.getElementById("sidebar");
  const backdrop = document.getElementById("sidebar-backdrop");
  if (toggle && sidebar) {
    const closeNav = () => {
      sidebar.classList.remove("open");
      if (backdrop) backdrop.classList.remove("open");
    };
    toggle.addEventListener("click", () => {
      sidebar.classList.toggle("open");
      if (backdrop) backdrop.classList.toggle("open");
    });
    if (backdrop) backdrop.addEventListener("click", closeNav);
  }

  const printBtn = document.getElementById("print");
  if (printBtn) {
    printBtn.addEventListener("click", () => window.print());
  }

  // Real-time final cost preview on the Bookings form
  const vehicleSelect = document.getElementById("booking-vehicle");
  const startInput = document.getElementById("booking-start");
  const finishInput = document.getElementById("booking-finish");
  const breakdownEl = document.getElementById("cost-breakdown");
  const totalEl = document.getElementById("cost-total");
  const previewBox = document.getElementById("booking-cost-preview");

  if (vehicleSelect && startInput && finishInput && breakdownEl && totalEl && previewBox) {
    const updateBookingCost = () => {
      const opt = vehicleSelect.options[vehicleSelect.selectedIndex];
      const rate = opt ? parseFloat(opt.getAttribute("data-rate") || "0") : 0;
      const startVal = startInput.value;
      const finishVal = finishInput.value;

      if (!startVal || !finishVal || !rate) {
        previewBox.classList.remove("invalid");
        breakdownEl.textContent = "Select a vehicle and valid pick-up / return dates to see the final cost.";
        totalEl.textContent = "AED 0.00";
        return;
      }

      const startDate = new Date(startVal + "T00:00:00");
      const finishDate = new Date(finishVal + "T00:00:00");
      const days = Math.round((finishDate - startDate) / 86400000);

      if (days <= 0) {
        previewBox.classList.add("invalid");
        breakdownEl.textContent = "Return date must be after the pick-up date.";
        totalEl.textContent = "Invalid dates";
        return;
      }

      const total = days * rate;
      previewBox.classList.remove("invalid");
      breakdownEl.textContent = `${days} day(s) × AED ${rate.toFixed(2)} / day`;
      totalEl.textContent = `AED ${total.toLocaleString("en-US", { minimumFractionDigits: 2, maximumFractionDigits: 2 })}`;
    };

    vehicleSelect.addEventListener("change", updateBookingCost);
    startInput.addEventListener("input", updateBookingCost);
    startInput.addEventListener("change", updateBookingCost);
    finishInput.addEventListener("input", updateBookingCost);
    finishInput.addEventListener("change", updateBookingCost);
    updateBookingCost();
  }
});
