document.addEventListener("DOMContentLoaded", () => {
  if (window.lucide) {
    window.lucide.createIcons();
  }

  // 1. Prevent accidental double form submission
  document.querySelectorAll("form[data-lock-submit]").forEach((form) => {
    form.addEventListener("submit", () => {
      const btn = form.querySelector('button[type="submit"]');
      if (btn && !btn.disabled) {
        setTimeout(() => {
          btn.disabled = true;
          btn.dataset.origText = btn.textContent;
          btn.textContent = "Processing...";
        }, 0);
      }
    });
  });

  // 2. Spotlight Carousel (dots + thumbnail pills)
  const slides = [...document.querySelectorAll(".spotlight-slide")];
  const slideTriggers = [...document.querySelectorAll("[data-slide-to]")];
  if (slides.length > 1) {
    let idx = 0;
    const showSlide = (n) => {
      idx = (n + slides.length) % slides.length;
      slides.forEach((s, i) => s.classList.toggle("active", i === idx));
      slideTriggers.forEach((btn) => btn.classList.toggle("active", Number(btn.dataset.slideTo) === idx));
    };
    slideTriggers.forEach((btn) => btn.addEventListener("click", () => showSlide(Number(btn.dataset.slideTo))));
    setInterval(() => showSlide(idx + 1), 6500);
  }

  // 3. Movie Detail: Date, Theatre & Format Filter
  const datePills = [...document.querySelectorAll(".date-pill")];
  const dateGroups = [...document.querySelectorAll(".date-group")];
  const formatChips = [...document.querySelectorAll("[data-format-filter]")];
  const theatreSelect = document.getElementById("theatre-filter");
  const noShowsMsg = document.getElementById("no-matching-shows");
  let activeFormat = "ALL";
  let activeTheatre = "ALL";

  const applyShowFilters = () => {
    const activeDate = document.querySelector(".date-pill.active")?.dataset.date;
    let totalVisibleTheatres = 0;

    dateGroups.forEach((group) => {
      const isDateMatch = !activeDate || group.dataset.date === activeDate;
      group.style.display = isDateMatch ? "block" : "none";
      if (!isDateMatch) return;

      group.querySelectorAll(".theatre-card").forEach((card) => {
        const theatreMatch = activeTheatre === "ALL" || card.dataset.theatreId === activeTheatre;
        let visibleSlots = 0;
        card.querySelectorAll(".slot-btn").forEach((slot) => {
          const ok = theatreMatch && (activeFormat === "ALL" || slot.dataset.format === activeFormat);
          slot.style.display = ok ? "flex" : "none";
          if (ok) visibleSlots++;
        });
        card.style.display = visibleSlots > 0 ? "grid" : "none";
        if (visibleSlots > 0) totalVisibleTheatres++;
      });
    });

    if (noShowsMsg) {
      noShowsMsg.style.display = totalVisibleTheatres === 0 ? "block" : "none";
    }
  };

  datePills.forEach((pill) => {
    pill.addEventListener("click", () => {
      datePills.forEach((p) => p.classList.remove("active"));
      pill.classList.add("active");
      applyShowFilters();
    });
  });

  formatChips.forEach((chip) => {
    chip.addEventListener("click", () => {
      formatChips.forEach((c) => c.classList.remove("active"));
      chip.classList.add("active");
      activeFormat = chip.dataset.formatFilter;
      applyShowFilters();
    });
  });

  if (theatreSelect) {
    theatreSelect.addEventListener("change", () => {
      activeTheatre = theatreSelect.value;
      applyShowFilters();
    });
  }

  if (datePills.length) applyShowFilters();

  // 4. Interactive Seat Selection & Simulated Checkout Modal
  const bookingForm = document.getElementById("booking-form");
  if (bookingForm) {
    const boxes = [...bookingForm.querySelectorAll('input[name="seat_ids"]')];
    const countEl = document.getElementById("selected-count");
    const pillsEl = document.getElementById("selected-pills");
    const subtotalEl = document.getElementById("subtotal-price");
    const feeEl = document.getElementById("fee-price");
    const totalEl = document.getElementById("total-price");
    const mobileCountEl = document.getElementById("mobile-selected-count");
    const mobileTotalEl = document.getElementById("mobile-total-price");
    const mobileCheckoutBtn = document.getElementById("mobile-checkout-btn");
    const openModalBtn = document.getElementById("open-checkout-modal");
    const modal = document.getElementById("checkout-modal");
    const modalSeats = document.getElementById("modal-seats");
    const modalFee = document.getElementById("modal-fee");
    const modalTotal = document.getElementById("modal-total");
    const feePct = Number(bookingForm.dataset.feePct || "0");

    const openCheckout = () => {
      const selected = boxes.filter((b) => b.checked);
      if (selected.length === 0) return;
      const subtotal = selected.reduce((sum, b) => sum + Number(b.dataset.price || 0), 0);
      const fee = Math.round(subtotal * feePct) / 100;
      const total = subtotal + fee;
      if (modalSeats) modalSeats.textContent = selected.map((b) => `${b.dataset.label} (${b.dataset.tier || "Seat"})`).join(", ");
      if (modalFee) modalFee.textContent = fee > 0 ? `₹${fee.toFixed(2)}` : "₹0.00 (Free)";
      if (modalTotal) modalTotal.textContent = `₹${total.toFixed(2)}`;
      modal?.classList.add("open");
    };

    const updateSeats = () => {
      const selected = boxes.filter((b) => b.checked);
      const subtotal = selected.reduce((sum, b) => sum + Number(b.dataset.price || 0), 0);
      const fee = Math.round(subtotal * feePct) / 100;
      const total = subtotal + fee;
      const countText = `${selected.length} seat${selected.length === 1 ? "" : "s"}`;

      if (countEl) countEl.textContent = countText;
      if (subtotalEl) subtotalEl.textContent = `₹${subtotal.toFixed(2)}`;
      if (feeEl) feeEl.textContent = fee > 0 ? `₹${fee.toFixed(2)}` : "₹0.00 (Free)";
      if (totalEl) totalEl.textContent = `₹${total.toFixed(2)}`;
      if (mobileCountEl) mobileCountEl.textContent = `${countText} selected`;
      if (mobileTotalEl) mobileTotalEl.textContent = `₹${total.toFixed(2)}`;

      if (pillsEl) {
        pillsEl.innerHTML = selected.length
          ? selected.map((b) => `
              <div class="seat-summary-item">
                <span class="seat-summary-left">
                  <span class="seat-summary-code mono">${b.dataset.label}</span>
                  <span class="seat-summary-tier">${b.dataset.tier || "Standard"}</span>
                </span>
                <span class="mono">₹${Number(b.dataset.price).toFixed(2)}</span>
              </div>
            `).join("")
          : '<p class="seat-empty-note">Select one or more available seats from the auditorium map.</p>';
      }

      const empty = selected.length === 0;
      if (openModalBtn) openModalBtn.disabled = empty;
      if (mobileCheckoutBtn) mobileCheckoutBtn.disabled = empty;
    };

    boxes.forEach((b) => {
      b.addEventListener("change", () => {
        b.nextElementSibling.classList.toggle("selected", b.checked);
        updateSeats();
      });
    });

    if (openModalBtn && modal) {
      openModalBtn.addEventListener("click", openCheckout);
    }
    if (mobileCheckoutBtn && modal) {
      mobileCheckoutBtn.addEventListener("click", openCheckout);
    }

    updateSeats();
  }

  // 5. Generic Modal Close Handlers (Esc + backdrop + close buttons)
  document.querySelectorAll("[data-close-modal]").forEach((btn) => {
    btn.addEventListener("click", () => {
      btn.closest(".modal-backdrop")?.classList.remove("open");
    });
  });

  document.querySelectorAll(".modal-backdrop").forEach((bd) => {
    bd.addEventListener("click", (e) => {
      if (e.target === bd) bd.classList.remove("open");
    });
  });

  document.addEventListener("keydown", (e) => {
    if (e.key === "Escape") {
      document.querySelectorAll(".modal-backdrop.open").forEach((m) => m.classList.remove("open"));
    }
  });

  // 6. Customer Bookings: Tabs + QR M-Ticket Modal
  const tabBtns = [...document.querySelectorAll(".tab-btn")];
  const tabPanes = [...document.querySelectorAll(".tab-pane")];
  tabBtns.forEach((btn) => {
    btn.addEventListener("click", () => {
      tabBtns.forEach((b) => b.classList.remove("active"));
      tabPanes.forEach((p) => p.classList.remove("active"));
      btn.classList.add("active");
      document.getElementById(`tab-${btn.dataset.tab}`)?.classList.add("active");
    });
  });

  const ticketModal = document.getElementById("eticket-modal");
  if (ticketModal) {
    document.querySelectorAll("[data-open-ticket]").forEach((btn) => {
      btn.addEventListener("click", () => {
        document.getElementById("tk-ref").textContent = btn.dataset.ref;
        document.getElementById("tk-title").textContent = btn.dataset.title;
        document.getElementById("tk-venue").textContent = btn.dataset.venue;
        document.getElementById("tk-time").textContent = btn.dataset.time;
        document.getElementById("tk-seats").textContent = btn.dataset.seats;
        document.getElementById("tk-amount").textContent = btn.dataset.amount;

        const qrContainer = document.getElementById("tk-qr");
        if (qrContainer) {
          qrContainer.innerHTML = "";
          if (window.QRCode) {
            new window.QRCode(qrContainer, {
              text: btn.dataset.qr || btn.dataset.ref,
              width: 128,
              height: 128,
              colorDark: "#090d16",
              colorLight: "#ffffff",
            });
          } else {
            qrContainer.textContent = btn.dataset.ref;
          }
        }
        ticketModal.classList.add("open");
      });
    });
  }

  // 7. Admin Sidebar Mobile Toggle + Backdrop + Close + Esc
  const sidebar = document.getElementById("admin-sidebar");
  const toggleBtn = document.getElementById("sidebar-toggle");
  const closeBtn = document.getElementById("sidebar-close");
  const backdrop = document.getElementById("sidebar-backdrop");
  if (sidebar && toggleBtn) {
    const closeSidebar = () => {
      sidebar.classList.remove("open");
      backdrop?.classList.remove("open");
    };
    toggleBtn.addEventListener("click", () => {
      const next = !sidebar.classList.contains("open");
      sidebar.classList.toggle("open", next);
      backdrop?.classList.toggle("open", next);
    });
    closeBtn?.addEventListener("click", closeSidebar);
    backdrop?.addEventListener("click", closeSidebar);
    document.addEventListener("keydown", (e) => {
      if (e.key === "Escape") closeSidebar();
    });
  }

  // 8. Debounced Admin Search Input
  document.querySelectorAll("input[data-debounce-submit]").forEach((inp) => {
    let timer = null;
    inp.addEventListener("input", () => {
      clearTimeout(timer);
      timer = setTimeout(() => inp.form?.submit(), 450);
    });
  });

  // 9. Password Visibility Toggles (Auth & Profile)
  document.querySelectorAll("[data-toggle-pw]").forEach((btn) => {
    btn.addEventListener("click", () => {
      const target = document.getElementById(btn.dataset.togglePw);
      if (!target) return;
      const show = target.type === "password";
      target.type = show ? "text" : "password";
      btn.textContent = show ? "Hide" : "Show";
      btn.setAttribute("aria-label", show ? "Hide password" : "Show password");
    });
  });

  // 10. Safe Form Confirmation Prompt (prevents inline JS quoting issues)
  document.querySelectorAll("form[data-confirm]").forEach((form) => {
    form.addEventListener("submit", (e) => {
      if (!window.confirm(form.dataset.confirm || "Proceed with this action?")) {
        e.preventDefault();
      }
    });
  });

  // 11. In-App Notification Bell Dropdown & Mark-Read
  const notifWrap = document.getElementById("notif-wrap");
  const notifToggle = document.getElementById("notif-toggle");
  const notifDropdown = document.getElementById("notif-dropdown");
  const notifBadge = document.getElementById("notif-badge");
  const notifDropReadAll = document.getElementById("notif-drop-readall");
  const csrfMeta = document.querySelector('meta[name="csrf-token"]')?.content || "";

  if (notifToggle && notifDropdown) {
    const closeNotifs = () => {
      notifDropdown.classList.remove("open");
      notifToggle.setAttribute("aria-expanded", "false");
    };
    notifToggle.addEventListener("click", (e) => {
      e.stopPropagation();
      const willOpen = !notifDropdown.classList.contains("open");
      notifDropdown.classList.toggle("open", willOpen);
      notifToggle.setAttribute("aria-expanded", String(willOpen));
    });
    document.addEventListener("click", (e) => {
      if (notifWrap && !notifWrap.contains(e.target)) closeNotifs();
    });
    document.addEventListener("keydown", (e) => {
      if (e.key === "Escape") closeNotifs();
    });
  }

  document.querySelectorAll("[data-notif-id]").forEach((link) => {
    link.addEventListener("click", () => {
      if (link.dataset.unread !== "1") return;
      const nid = link.dataset.notifId;
      fetch(`/notifications/${nid}/read`, {
        method: "POST",
        headers: { "X-CSRF-Token": csrfMeta, "X-Requested-With": "fetch" },
        keepalive: true,
      }).catch(() => {});
    });
  });

  if (notifDropReadAll) {
    notifDropReadAll.addEventListener("click", async () => {
      const res = await fetch("/notifications/read-all", {
        method: "POST",
        headers: { "X-CSRF-Token": csrfMeta, "X-Requested-With": "fetch" },
      });
      if (!res.ok) return;
      notifDropdown?.querySelectorAll(".is-unread").forEach((el) => el.classList.remove("is-unread"));
      notifDropdown?.querySelectorAll(".notif-dot").forEach((el) => el.remove());
      if (notifBadge) {
        notifBadge.textContent = "0";
        notifBadge.classList.add("hidden");
      }
      notifDropReadAll.remove();
    });
  }
});

function fillDemo(email, password) {
  const emailEl = document.getElementById("auth-email");
  const passEl = document.getElementById("auth-password");
  if (emailEl && passEl) {
    emailEl.value = email;
    passEl.value = password;
  }
}
