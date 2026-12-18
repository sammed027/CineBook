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
      const errEl = document.getElementById("checkout-error");
      if (errEl) {
        errEl.style.display = "none";
        errEl.textContent = "";
      }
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

  // 4b. Reusable Razorpay Payment Handler (works on Checkout Modal with optional snacks)
  const attachRazorpayCheckout = (checkoutForm, getSeatIds, getFoodState) => {
    const rzpBtn = document.getElementById("razorpay-pay-btn");
    if (!rzpBtn || !checkoutForm) return;
    const pMode = checkoutForm.dataset.paymentMode;
    if (pMode !== "razorpay_test" && pMode !== "razorpay_live") return;

    const errEl = document.getElementById("checkout-error");
    const showCheckoutError = (msg) => {
      if (!errEl) return;
      errEl.textContent = msg;
      errEl.style.display = "block";
    };
    const resetPayBtn = () => {
      rzpBtn.disabled = false;
      rzpBtn.textContent = "Proceed to Pay";
    };

    rzpBtn.addEventListener("click", async () => {
      const selectedIds = getSeatIds();
      const foodState = getFoodState ? getFoodState() : { items: [], skip: true };
      const showId = Number(checkoutForm.querySelector('input[name="show_id"]')?.value || 0);
      const csrfToken = checkoutForm.querySelector('input[name="csrf_token"]')?.value
        || document.querySelector('meta[name="csrf-token"]')?.content
        || "";
      if (!selectedIds.length || !showId) {
        showCheckoutError("Select at least one seat before proceeding.");
        return;
      }
      if (errEl) {
        errEl.style.display = "none";
        errEl.textContent = "";
      }
      rzpBtn.disabled = true;
      rzpBtn.textContent = "Creating Order...";

      try {
        const orderRes = await fetch("/api/create-order", {
          method: "POST",
          headers: { "Content-Type": "application/json", "X-CSRF-Token": csrfToken },
          body: JSON.stringify({
            show_id: showId,
            seat_ids: selectedIds,
            food_items: foodState.items,
            skip_food: foodState.skip,
          }),
        });
        const orderData = await orderRes.json().catch(() => ({}));
        if (!orderRes.ok || !orderData.order_id) {
          showCheckoutError(orderData.error || "Unable to initialize payment order. Please try again.");
          resetPayBtn();
          return;
        }
        if (typeof window.Razorpay !== "function") {
          showCheckoutError("Razorpay Checkout failed to load. Check your network connection and retry.");
          resetPayBtn();
          return;
        }

        rzpBtn.textContent = "Waiting for Payment...";
        const options = {
          key: orderData.key_id || checkoutForm.dataset.razorpayKey,
          amount: orderData.amount,
          currency: orderData.currency || "INR",
          name: "CineBook",
          description: checkoutForm.dataset.movieTitle || "Movie Ticket Booking",
          order_id: orderData.order_id,
          prefill: {
            name: checkoutForm.dataset.userName || "",
            email: checkoutForm.dataset.userEmail || "",
          },
          theme: { color: "#e84a5f" },
          handler: async (response) => {
            rzpBtn.textContent = "Verifying Payment...";
            try {
              const verifyRes = await fetch("/api/verify-payment", {
                method: "POST",
                headers: { "Content-Type": "application/json", "X-CSRF-Token": csrfToken },
                body: JSON.stringify({
                  show_id: showId,
                  seat_ids: selectedIds,
                  razorpay_order_id: response.razorpay_order_id,
                  razorpay_payment_id: response.razorpay_payment_id,
                  razorpay_signature: response.razorpay_signature,
                }),
              });
              const verifyData = await verifyRes.json().catch(() => ({}));
              if (verifyRes.ok && verifyData.success && verifyData.redirect_url) {
                window.location.assign(verifyData.redirect_url);
                return;
              }
              showCheckoutError(verifyData.error || "Payment verification failed. Seats were not booked.");
              resetPayBtn();
            } catch (_err) {
              showCheckoutError("Network error while verifying payment. Check My Bookings before retrying.");
              resetPayBtn();
            }
          },
          modal: {
            ondismiss: async () => {
              await fetch("/api/payment-failed", {
                method: "POST",
                headers: { "Content-Type": "application/json", "X-CSRF-Token": csrfToken },
                body: JSON.stringify({
                  razorpay_order_id: orderData.order_id,
                  reason: "Payment window closed before completion.",
                }),
              }).catch(() => {});
              showCheckoutError("Payment cancelled before completion. No seats were charged.");
              resetPayBtn();
            },
          },
        };

        const rzp = new window.Razorpay(options);
        rzp.on("payment.failed", async (resp) => {
          const desc = resp?.error?.description || "Payment was declined by the gateway.";
          await fetch("/api/payment-failed", {
            method: "POST",
            headers: { "Content-Type": "application/json", "X-CSRF-Token": csrfToken },
            body: JSON.stringify({ razorpay_order_id: orderData.order_id, reason: desc }),
          }).catch(() => {});
          showCheckoutError(desc);
          resetPayBtn();
        });
        rzp.open();
      } catch (_err) {
        showCheckoutError("Unable to reach the payment endpoint. Please retry.");
        resetPayBtn();
      }
    });
  };

  // 4c. Optional Food & Beverage Ordering Flow (/show/<id>/food)
  const foodExp = document.getElementById("food-experience");
  const foodCheckoutForm = document.getElementById("food-checkout-form");
  if (foodExp && foodCheckoutForm) {
    const ticketTotal = Number(foodExp.dataset.ticketTotal || "0");
    const foodTaxPct = Number(foodExp.dataset.foodTaxPct || "5");
    const cart = new Map(); // key = `${id}:${size}` -> { food_item_id, name, size, price, quantity }
    let skipFoodMode = false;

    const cartCountEl = document.getElementById("food-cart-count");
    const cartListEl = document.getElementById("food-cart-list");
    const foodSubEl = document.getElementById("food-subtotal-display");
    const foodTaxEl = document.getElementById("food-tax-display");
    const grandTotalEl = document.getElementById("grand-total-display");
    const mobileSummaryEl = document.getElementById("mobile-food-summary");
    const mobileGrandEl = document.getElementById("mobile-grand-total");
    const foodItemsInput = document.getElementById("food-items-input");
    const skipFoodInput = document.getElementById("skip-food-input");
    const checkoutModal = document.getElementById("checkout-modal");

    const computeFoodTotals = (itemsArr) => {
      const subtotal = itemsArr.reduce((acc, it) => acc + it.price * it.quantity, 0);
      const tax = Math.round(subtotal * foodTaxPct) / 100;
      const grand = ticketTotal + subtotal + tax;
      const count = itemsArr.reduce((acc, it) => acc + it.quantity, 0);
      return { subtotal, tax, grand, count };
    };

    const escapeHtml = (str) => String(str)
      .replace(/&/g, "&amp;")
      .replace(/</g, "&lt;")
      .replace(/>/g, "&gt;")
      .replace(/"/g, "&quot;");

    const syncCartUI = () => {
      const items = [...cart.values()];
      const { subtotal, tax, grand, count } = computeFoodTotals(items);

      if (cartCountEl) cartCountEl.textContent = `${count} item${count === 1 ? "" : "s"}`;
      if (foodSubEl) foodSubEl.textContent = `₹${subtotal.toFixed(2)}`;
      if (foodTaxEl) foodTaxEl.textContent = `₹${tax.toFixed(2)}`;
      if (grandTotalEl) grandTotalEl.textContent = `₹${grand.toFixed(2)}`;

      const seatCnt = foodCheckoutForm.querySelectorAll('input[name="seat_ids"]').length;
      if (mobileSummaryEl) {
        mobileSummaryEl.textContent = `${seatCnt} seat${seatCnt === 1 ? "" : "s"} · ${count} snack${count === 1 ? "" : "s"}`;
      }
      if (mobileGrandEl) mobileGrandEl.textContent = `₹${grand.toFixed(2)}`;

      if (cartListEl) {
        cartListEl.innerHTML = items.length
          ? items.map((it) => {
              const key = `${it.food_item_id}:${it.size}`;
              const sizeTag = it.size !== "Regular" ? ` (${escapeHtml(it.size)})` : "";
              return `
                <div class="food-cart-row" data-cart-key="${escapeHtml(key)}">
                  <div class="food-cart-info">
                    <strong>${escapeHtml(it.name)}${sizeTag}</strong>
                    <span class="mono muted">₹${(it.price * it.quantity).toFixed(2)}</span>
                  </div>
                  <div class="food-cart-actions">
                    <button type="button" class="cart-mini-btn" data-cart-delta="-1" data-key="${escapeHtml(key)}" aria-label="Decrease quantity">−</button>
                    <span class="mono">${it.quantity}</span>
                    <button type="button" class="cart-mini-btn" data-cart-delta="1" data-key="${escapeHtml(key)}" aria-label="Increase quantity">+</button>
                    <button type="button" class="cart-remove-btn" data-cart-remove="${escapeHtml(key)}" aria-label="Remove item">×</button>
                  </div>
                </div>
              `;
            }).join("")
          : '<p class="seat-empty-note">No snacks added yet. Snacks are completely optional.</p>';
      }
    };

    // Category filters
    const catBtns = [...foodExp.querySelectorAll("[data-food-cat]")];
    const catSections = [...foodExp.querySelectorAll("[data-cat-section]")];
    catBtns.forEach((btn) => {
      btn.addEventListener("click", () => {
        catBtns.forEach((b) => b.classList.remove("active"));
        btn.classList.add("active");
        const target = btn.dataset.foodCat;
        catSections.forEach((sec) => {
          sec.style.display = (target === "ALL" || sec.dataset.catSection === target) ? "" : "none";
        });
      });
    });

    // Product card interactions (size selector, qty stepper, Add button)
    foodExp.querySelectorAll(".food-card").forEach((card) => {
      const priceEl = card.querySelector("[data-card-price]");
      const qtyValEl = card.querySelector("[data-qty-val]");
      const sizeButtons = [...card.querySelectorAll("[data-select-size]")];

      sizeButtons.forEach((szBtn) => {
        szBtn.addEventListener("click", () => {
          sizeButtons.forEach((b) => b.classList.remove("active"));
          szBtn.classList.add("active");
          card.dataset.size = szBtn.dataset.selectSize;
          if (priceEl) priceEl.textContent = `₹${Number(szBtn.dataset.sizePrice).toFixed(2)}`;
        });
      });

      card.querySelectorAll("[data-qty-step]").forEach((stepBtn) => {
        stepBtn.addEventListener("click", () => {
          const cur = Number(qtyValEl?.textContent || "1");
          const next = Math.max(1, Math.min(20, cur + Number(stepBtn.dataset.qtyStep)));
          if (qtyValEl) qtyValEl.textContent = String(next);
        });
      });

      const addBtn = card.querySelector("[data-add-food]");
      addBtn?.addEventListener("click", () => {
        const fid = Number(card.dataset.foodId);
        const name = card.dataset.foodName;
        const size = card.dataset.size || "Regular";
        const sizePrices = JSON.parse(card.dataset.sizePrices || "{}");
        const price = Number(sizePrices[size] ?? Object.values(sizePrices)[0] ?? 0);
        const qty = Number(qtyValEl?.textContent || "1");
        const key = `${fid}:${size}`;

        if (cart.has(key)) {
          const existing = cart.get(key);
          existing.quantity = Math.min(20, existing.quantity + qty);
        } else {
          cart.set(key, { food_item_id: fid, name, size, price, quantity: qty });
        }
        if (qtyValEl) qtyValEl.textContent = "1";
        addBtn.textContent = "Added ✓";
        setTimeout(() => { addBtn.textContent = "Add"; }, 800);
        syncCartUI();
      });
    });

    // Cart item increment/decrement/remove delegation
    cartListEl?.addEventListener("click", (e) => {
      const deltaBtn = e.target.closest("[data-cart-delta]");
      if (deltaBtn) {
        const key = deltaBtn.dataset.key;
        const entry = cart.get(key);
        if (!entry) return;
        const nextQty = entry.quantity + Number(deltaBtn.dataset.cartDelta);
        if (nextQty <= 0) {
          cart.delete(key);
        } else {
          entry.quantity = Math.min(20, nextQty);
        }
        syncCartUI();
        return;
      }
      const removeBtn = e.target.closest("[data-cart-remove]");
      if (removeBtn) {
        cart.delete(removeBtn.dataset.cartRemove);
        syncCartUI();
      }
    });

    const openFoodCheckoutModal = (forceSkip) => {
      skipFoodMode = Boolean(forceSkip);
      const items = skipFoodMode ? [] : [...cart.values()];
      const { subtotal, tax, grand } = computeFoodTotals(items);

      if (skipFoodInput) skipFoodInput.value = skipFoodMode ? "1" : "0";
      if (foodItemsInput) {
        foodItemsInput.value = JSON.stringify(
          items.map((it) => ({ food_item_id: it.food_item_id, size: it.size, quantity: it.quantity }))
        );
      }

      const modalFoodEl = document.getElementById("modal-food-items");
      const modalFoodSubEl = document.getElementById("modal-food-sub");
      const modalFoodTaxEl = document.getElementById("modal-food-tax");
      const modalTotalEl = document.getElementById("modal-total");
      const pickupNoteEl = document.getElementById("modal-pickup-note");
      const errEl = document.getElementById("checkout-error");

      if (modalFoodEl) {
        modalFoodEl.textContent = items.length
          ? items.map((it) => `${it.name}${it.size !== "Regular" ? ` (${it.size})` : ""} × ${it.quantity}`).join(", ")
          : "None (Tickets Only)";
      }
      if (modalFoodSubEl) modalFoodSubEl.textContent = `₹${subtotal.toFixed(2)}`;
      if (modalFoodTaxEl) modalFoodTaxEl.textContent = `₹${tax.toFixed(2)}`;
      if (modalTotalEl) modalTotalEl.textContent = `₹${grand.toFixed(2)}`;
      if (pickupNoteEl) pickupNoteEl.style.display = items.length ? "flex" : "none";
      if (errEl) {
        errEl.style.display = "none";
        errEl.textContent = "";
      }

      checkoutModal?.classList.add("open");
    };

    document.getElementById("food-continue-payment-btn")?.addEventListener("click", () => openFoodCheckoutModal(false));
    document.getElementById("mobile-food-pay-btn")?.addEventListener("click", () => openFoodCheckoutModal(false));
    document.getElementById("food-skip-snacks-btn")?.addEventListener("click", () => openFoodCheckoutModal(true));
    document.getElementById("mobile-food-skip-btn")?.addEventListener("click", () => openFoodCheckoutModal(true));

    attachRazorpayCheckout(
      foodCheckoutForm,
      () => [...foodCheckoutForm.querySelectorAll('input[name="seat_ids"]')].map((el) => Number(el.value)),
      () => ({
        skip: skipFoodMode,
        items: skipFoodMode
          ? []
          : [...cart.values()].map((it) => ({
              food_item_id: it.food_item_id,
              size: it.size,
              quantity: it.quantity,
            })),
      })
    );

    syncCartUI();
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
  // Shared QR renderer helper for Ticket QR & Food Pickup QR
  const renderQrPass = (containerId, payloadText, fallbackText) => {
    const qrContainer = document.getElementById(containerId);
    if (!qrContainer) return;
    qrContainer.innerHTML = "";
    if (window.QRCode) {
      new window.QRCode(qrContainer, {
        text: payloadText || fallbackText,
        width: 132,
        height: 132,
        colorDark: "#090d16",
        colorLight: "#ffffff",
      });
    } else {
      qrContainer.textContent = fallbackText;
    }
  };

  if (ticketModal) {
    document.querySelectorAll("[data-open-ticket]").forEach((btn) => {
      btn.addEventListener("click", () => {
        document.getElementById("tk-ref").textContent = btn.dataset.ref;
        document.getElementById("tk-title").textContent = btn.dataset.title;
        document.getElementById("tk-venue").textContent = btn.dataset.venue;
        document.getElementById("tk-time").textContent = btn.dataset.time;
        document.getElementById("tk-seats").textContent = btn.dataset.seats;
        document.getElementById("tk-amount").textContent = btn.dataset.amount;

        const foodWrap = document.getElementById("tk-food-wrap");
        const foodEl = document.getElementById("tk-food");
        if (foodWrap && foodEl) {
          if (btn.dataset.food) {
            foodEl.textContent = btn.dataset.food;
            foodWrap.style.display = "flex";
          } else {
            foodWrap.style.display = "none";
          }
        }
        document.getElementById("congrats-modal")?.classList.remove("open");

        renderQrPass("tk-qr", btn.dataset.qr, btn.dataset.ref);
        ticketModal.classList.add("open");
      });
    });
  }

  // 6b. Food Pickup QR Pass Modal
  const foodQrModal = document.getElementById("food-qr-modal");
  if (foodQrModal) {
    document.querySelectorAll("[data-open-food-qr]").forEach((btn) => {
      btn.addEventListener("click", () => {
        const ref = btn.dataset.foodRef || "";
        const st = btn.dataset.status || "Pending";
        document.getElementById("fqr-ref").textContent = ref;
        document.getElementById("fqr-theatre").textContent = `${btn.dataset.theatre || "Theatre"} Counter`;
        document.getElementById("fqr-show").textContent = `${btn.dataset.movie || ""} · ${btn.dataset.time || ""}`;
        document.getElementById("fqr-items").textContent = btn.dataset.items || "—";
        document.getElementById("fqr-code").textContent = btn.dataset.foodQr || ref;
        const stPill = document.getElementById("fqr-status-pill");
        if (stPill) {
          stPill.textContent = st;
          stPill.className = `food-status-tag food-st-${st.toLowerCase().replace(/\s+/g, "-")}`;
        }
        renderQrPass("fqr-qr", btn.dataset.foodQr, ref);
        foodQrModal.classList.add("open");
      });
    });
  }

  // 6c. Live Food Order Preparation Tracker & Polling (/api/food-orders/<ref>/status)
  const trackers = [...document.querySelectorAll("[data-food-tracker]")];
  if (trackers.length) {
    const STAGE_ORDER = ["Pending", "Preparing", "Ready for Pickup", "Collected"];
    const readyToast = document.getElementById("food-ready-toast");

    const paintTracker = (trackerEl, status) => {
      const idx = STAGE_ORDER.indexOf(status);
      const ref = trackerEl.dataset.foodTracker;
      trackerEl.dataset.foodStatus = status;

      trackerEl.querySelectorAll("[data-tracker-step]").forEach((stepEl, i) => {
        stepEl.classList.toggle("is-done", idx >= 0 && i < idx);
        stepEl.classList.toggle("is-current", i === idx);
        stepEl.classList.toggle("is-ready", status === "Ready for Pickup" && i === idx);
      });

      const badge = document.getElementById(`food-badge-${ref}`);
      if (badge) {
        badge.textContent = status;
        badge.className = `food-status-tag food-st-${status.toLowerCase().replace(/\s+/g, "-")}`;
      }
      const qrBtn = document.getElementById(`food-qr-btn-${ref}`);
      if (qrBtn) {
        qrBtn.dataset.status = status;
        if (status === "Cancelled") qrBtn.style.display = "none";
      }
    };

    const showReadyBanner = (ref, theatreName) => {
      if (!readyToast) return;
      readyToast.textContent = `Snacks Ready for Pickup! Order ${ref} is ready at ${theatreName || "theatre"} counter. Present your Food Pickup QR code.`;
      readyToast.style.display = "flex";
    };

    trackers.forEach((tr) => paintTracker(tr, tr.dataset.foodStatus || "Pending"));

    const hasActiveTrackers = () => trackers.some((tr) => {
      const st = tr.dataset.foodStatus;
      return st !== "Collected" && st !== "Cancelled";
    });

    const pollTrackerStatuses = async () => {
      if (document.hidden) return;
      for (const tr of trackers) {
        const prev = tr.dataset.foodStatus || "Pending";
        if (prev === "Collected" || prev === "Cancelled") continue;
        const ref = tr.dataset.foodTracker;
        try {
          const res = await fetch(`/api/food-orders/${encodeURIComponent(ref)}/status`, {
            headers: { "X-Requested-With": "fetch" },
          });
          if (!res.ok) continue;
          const data = await res.json();
          if (data.status && data.status !== prev) {
            paintTracker(tr, data.status);
            if (data.status === "Ready for Pickup" && (prev === "Pending" || prev === "Preparing")) {
              showReadyBanner(ref, data.theatre_name || tr.dataset.foodTheatre);
            }
          }
        } catch (_err) {
          // Non-fatal network glitch; next poll retries cleanly
        }
      }
      if (!hasActiveTrackers()) clearInterval(pollTimer);
    };

    let pollTimer = null;
    if (hasActiveTrackers()) {
      pollTimer = setInterval(pollTrackerStatuses, 8000);
    }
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

  // 10. Subtle Cinematic Congratulations Confetti
  const confettiRoot = document.getElementById("congrats-confetti");
  if (confettiRoot && !window.matchMedia("(prefers-reduced-motion: reduce)").matches) {
    const palette = ["#f0c05a", "#e84a5f", "#f4f7fb", "#34d399", "#ffd97d"];
    const frag = document.createDocumentFragment();
    for (let i = 0; i < 36; i++) {
      const piece = document.createElement("span");
      piece.className = "confetti-piece";
      piece.style.left = `${(i * 2.8 + (i % 5) * 1.7) % 100}%`;
      piece.style.backgroundColor = palette[i % palette.length];
      piece.style.animationDelay = `${(i % 9) * 0.12}s`;
      piece.style.animationDuration = `${2.4 + (i % 4) * 0.45}s`;
      frag.appendChild(piece);
    }
    confettiRoot.appendChild(frag);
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
