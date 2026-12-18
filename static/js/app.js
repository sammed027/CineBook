document.addEventListener("DOMContentLoaded", () => {
  if (window.lucide) {
    window.lucide.createIcons();
  }

  const prefersReducedMotion = window.matchMedia && window.matchMedia("(prefers-reduced-motion: reduce)").matches;

  // 0a. Liquid-Glass Scroll Entrance Reveals (respects prefers-reduced-motion)
  const revealEls = [...document.querySelectorAll("[data-reveal]")];
  if (revealEls.length) {
    if (prefersReducedMotion || !("IntersectionObserver" in window)) {
      revealEls.forEach((el) => el.classList.add("is-visible"));
    } else {
      const revObserver = new IntersectionObserver(
        (entries) => {
          entries.forEach((entry) => {
            if (entry.isIntersecting) {
              entry.target.classList.add("is-visible");
              revObserver.unobserve(entry.target);
            }
          });
        },
        { threshold: 0.01, rootMargin: "120px 0px 120px 0px" }
      );
      revealEls.forEach((el) => revObserver.observe(el));
    }
  }

  // 0b. Mobile Header Search Sheet Toggle
  const mobileSearchBtn = document.getElementById("mobile-search-toggle");
  const mobileSearchSheet = document.getElementById("mobile-search-sheet");
  const mobileSearchInput = document.getElementById("mobile-search-input");
  const toggleMobileSearch = (forceOpen) => {
    if (!mobileSearchSheet) return;
    const willOpen = typeof forceOpen === "boolean" ? forceOpen : !mobileSearchSheet.classList.contains("open");
    mobileSearchSheet.classList.toggle("open", willOpen);
    mobileSearchBtn?.setAttribute("aria-expanded", String(willOpen));
    if (willOpen) setTimeout(() => mobileSearchInput?.focus(), 60);
  };
  mobileSearchBtn?.addEventListener("click", (e) => {
    e.stopPropagation();
    toggleMobileSearch();
  });
  document.addEventListener("click", (e) => {
    if (mobileSearchSheet?.classList.contains("open") && !e.target.closest(".nav-shell")) {
      toggleMobileSearch(false);
    }
  });
  document.querySelectorAll("[data-dock-search]").forEach((el) => {
    el.addEventListener("click", () => toggleMobileSearch(true));
  });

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

  // 2. Spotlight Carousel (dots + thumbnail pills, pauses under reduced motion)
  const slides = [...document.querySelectorAll(".spotlight-slide")];
  const slideTriggers = [...document.querySelectorAll("[data-slide-to]")];
  if (slides.length > 1) {
    let idx = 0;
    let carouselTimer = null;
    const showSlide = (n) => {
      idx = (n + slides.length) % slides.length;
      slides.forEach((s, i) => s.classList.toggle("active", i === idx));
      slideTriggers.forEach((btn) => btn.classList.toggle("active", Number(btn.dataset.slideTo) === idx));
    };
    slideTriggers.forEach((btn) => {
      btn.addEventListener("click", () => {
        showSlide(Number(btn.dataset.slideTo));
        if (carouselTimer) {
          clearInterval(carouselTimer);
          carouselTimer = null;
        }
      });
    });
    if (!prefersReducedMotion) {
      carouselTimer = setInterval(() => showSlide(idx + 1), 6500);
    }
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

  // 11. CineBook Memories: Interactive Star Picker & Passport Review Modal
  const syncStarPicker = (pickerEl, value) => {
    const val = Math.max(1, Math.min(5, Number(value) || 5));
    const inputEl = pickerEl.querySelector("[data-star-value]");
    if (inputEl) inputEl.value = String(val);
    pickerEl.querySelectorAll("[data-star]").forEach((btn) => {
      btn.classList.toggle("active", Number(btn.dataset.star) <= val);
    });
  };

  document.querySelectorAll("[data-star-picker]").forEach((picker) => {
    picker.querySelectorAll("[data-star]").forEach((btn) => {
      btn.addEventListener("click", () => syncStarPicker(picker, btn.dataset.star));
    });
  });

  const passportRevModal = document.getElementById("passport-review-modal");
  if (passportRevModal) {
    const prmPicker = document.getElementById("prm-star-picker");
    const prmDelForm = document.getElementById("passport-delete-review-form");
    document.querySelectorAll("[data-open-review-modal]").forEach((btn) => {
      btn.addEventListener("click", () => {
        const revId = btn.dataset.reviewId || "";
        document.getElementById("prm-title").textContent = revId
          ? `Edit Review — ${btn.dataset.movieTitle}`
          : `Rate ${btn.dataset.movieTitle}`;
        document.getElementById("prm-movie-id").value = btn.dataset.movieId || "";
        document.getElementById("prm-headline").value = btn.dataset.headline || "";
        document.getElementById("prm-body").value = btn.dataset.reviewText || "";
        if (prmPicker) syncStarPicker(prmPicker, btn.dataset.rating || 5);
        if (prmDelForm) {
          if (revId) {
            prmDelForm.action = `/memories/reviews/${revId}/delete`;
            prmDelForm.style.display = "block";
          } else {
            prmDelForm.style.display = "none";
          }
        }
        passportRevModal.classList.add("open");
      });
    });
  }

  // 12. CineBook Memories: Client-Side 1080x1350 Movie Memory Card Canvas Generator
  const memModal = document.getElementById("memory-card-modal");
  const memCanvas = document.getElementById("memory-canvas");
  if (memModal && memCanvas) {
    const ctx = memCanvas.getContext("2d");
    const dlBtn = document.getElementById("download-memory-btn");
    const shareBtn = document.getElementById("share-memory-btn");
    const shareNote = document.getElementById("memory-share-note");
    let currentCardMeta = null;

    const wrapCanvasLines = (text, maxWidth, maxLines) => {
      const words = String(text || "").trim().split(/\s+/).filter(Boolean);
      const lines = [];
      let line = "";
      for (const word of words) {
        const candidate = line ? `${line} ${word}` : word;
        if (ctx.measureText(candidate).width > maxWidth && line) {
          lines.push(line);
          line = word;
          if (lines.length >= maxLines) break;
        } else {
          line = candidate;
        }
      }
      if (line && lines.length < maxLines) lines.push(line);
      if (lines.length === maxLines && words.length > lines.join(" ").split(" ").length) {
        lines[maxLines - 1] = `${lines[maxLines - 1].replace(/[.,!?]+$/, "")}...`;
      }
      return lines;
    };

    const drawRoundedRect = (x, y, w, h, r) => {
      ctx.beginPath();
      ctx.moveTo(x + r, y);
      ctx.arcTo(x + w, y, x + w, y + h, r);
      ctx.arcTo(x + w, y + h, x, y + h, r);
      ctx.arcTo(x, y + h, x, y, r);
      ctx.arcTo(x, y, x + w, y, r);
      ctx.closePath();
    };

    const drawTypographyPosterFallback = (x, y, w, h, meta) => {
      const pGrad = ctx.createLinearGradient(x, y, x + w, y + h);
      pGrad.addColorStop(0, "#15253b");
      pGrad.addColorStop(1, "#091320");
      drawRoundedRect(x, y, w, h, 24);
      ctx.fillStyle = pGrad;
      ctx.fill();
      ctx.strokeStyle = "rgba(240, 192, 90, 0.55)";
      ctx.lineWidth = 3;
      ctx.stroke();

      ctx.fillStyle = "#f0c05a";
      ctx.font = "700 22px Inter, sans-serif";
      ctx.textAlign = "center";
      ctx.fillText("CINEBOOK FEATURE FILM", x + w / 2, y + 110);

      ctx.fillStyle = "#f4f7fb";
      ctx.font = "800 46px 'Plus Jakarta Sans', sans-serif";
      const lines = wrapCanvasLines(meta.title, w - 70, 4);
      lines.forEach((ln, idx) => {
        ctx.fillText(ln, x + w / 2, y + h / 2 - ((lines.length - 1) * 28) + idx * 58);
      });

      ctx.fillStyle = "#a9bcd2";
      ctx.font = "600 22px Inter, sans-serif";
      ctx.fillText(meta.genre || "Cinema Premiere", x + w / 2, y + h - 80);
    };

    const renderMemoryCardCanvas = (meta, posterImg) => {
      const W = 1080;
      const H = 1350;
      ctx.clearRect(0, 0, W, H);

      // Background midnight navy gradient
      const bg = ctx.createLinearGradient(0, 0, 0, H);
      bg.addColorStop(0, "#07101c");
      bg.addColorStop(0.55, "#0d1b2f");
      bg.addColorStop(1, "#081220");
      ctx.fillStyle = bg;
      ctx.fillRect(0, 0, W, H);

      // Subtle outer gold cinema border
      drawRoundedRect(36, 36, W - 72, H - 72, 28);
      ctx.strokeStyle = "rgba(240, 192, 90, 0.42)";
      ctx.lineWidth = 3;
      ctx.stroke();

      // Header bar
      ctx.textAlign = "left";
      ctx.fillStyle = "#f0c05a";
      ctx.font = "700 24px Inter, sans-serif";
      ctx.fillText("CINEBOOK MEMORY PASSPORT", 84, 108);

      ctx.textAlign = "right";
      ctx.fillStyle = "#a9bcd2";
      ctx.font = "600 22px 'JetBrains Mono', monospace";
      ctx.fillText("VERIFIED WATCH", W - 84, 108);

      // Centered Poster Frame (480 x 680)
      const pw = 460;
      const ph = 660;
      const px = (W - pw) / 2;
      const py = 154;

      if (posterImg) {
        ctx.save();
        drawRoundedRect(px, py, pw, ph, 24);
        ctx.clip();
        ctx.drawImage(posterImg, px, py, pw, ph);
        ctx.restore();
        drawRoundedRect(px, py, pw, ph, 24);
        ctx.strokeStyle = "rgba(240, 192, 90, 0.5)";
        ctx.lineWidth = 3;
        ctx.stroke();
      } else {
        drawTypographyPosterFallback(px, py, pw, ph, meta);
      }

      // Movie Title
      ctx.textAlign = "center";
      ctx.fillStyle = "#f4f7fb";
      ctx.font = "800 44px 'Plus Jakarta Sans', sans-serif";
      const titleLines = wrapCanvasLines(meta.title, W - 180, 2);
      titleLines.forEach((ln, idx) => {
        ctx.fillText(ln, W / 2, 886 + idx * 54);
      });

      const metaY = titleLines.length > 1 ? 992 : 950;

      // Star Rating
      const starsNum = Number(meta.rating || 0);
      ctx.fillStyle = "#f0c05a";
      ctx.font = "700 38px Inter, sans-serif";
      if (starsNum > 0) {
        const starsStr = `${"★".repeat(starsNum)}${"☆".repeat(5 - starsNum)}  ${starsNum}/5`;
        ctx.fillText(starsStr, W / 2, metaY);
      } else {
        ctx.font = "600 24px Inter, sans-serif";
        ctx.fillText("★ WATCHED IN THEATRE", W / 2, metaY);
      }

      // Date & Theatre Venue
      ctx.fillStyle = "#cbd5e1";
      ctx.font = "600 26px Inter, sans-serif";
      ctx.fillText(`${meta.date}  ·  ${meta.theatre}`, W / 2, metaY + 56);

      // Optional Quote
      if (meta.quote) {
        ctx.fillStyle = "#e2e8f0";
        ctx.font = "italic 25px Inter, sans-serif";
        const qLines = wrapCanvasLines(`"${meta.quote}"`, W - 220, 2);
        qLines.forEach((ql, idx) => {
          ctx.fillText(ql, W / 2, metaY + 120 + idx * 36);
        });
      }

      // Footer Branding
      ctx.strokeStyle = "rgba(240, 192, 90, 0.25)";
      ctx.lineWidth = 2;
      ctx.beginPath();
      ctx.moveTo(84, H - 122);
      ctx.lineTo(W - 84, H - 122);
      ctx.stroke();

      ctx.textAlign = "left";
      ctx.fillStyle = "#e84a5f";
      ctx.font = "800 28px 'Plus Jakarta Sans', sans-serif";
      ctx.fillText("CineBook", 84, H - 74);

      ctx.textAlign = "right";
      ctx.fillStyle = "#94a3b8";
      ctx.font = "500 20px Inter, sans-serif";
      ctx.fillText("Memories · Smart Cinema Experience", W - 84, H - 74);
    };

    const loadAndDrawMemoryCard = (meta) => {
      currentCardMeta = meta;
      if (shareNote) shareNote.textContent = "";
      renderMemoryCardCanvas(meta, null);
      if (!meta.poster) return;

      const img = new Image();
      img.crossOrigin = "anonymous";
      img.onload = () => {
        renderMemoryCardCanvas(meta, img);
        // Verify canvas is not CORS-tainted before enabling export; fallback to typography if tainted
        try {
          memCanvas.toDataURL("image/png");
        } catch (_corsErr) {
          renderMemoryCardCanvas(meta, null);
          if (shareNote) shareNote.textContent = "External poster CORS restricted — generated clean typography Memory Card.";
        }
      };
      img.onerror = () => {
        renderMemoryCardCanvas(meta, null);
      };
      img.src = meta.poster;
    };

    document.querySelectorAll("[data-open-memory-card]").forEach((btn) => {
      btn.addEventListener("click", () => {
        loadAndDrawMemoryCard({
          title: btn.dataset.title || "Movie",
          poster: btn.dataset.poster || "",
          genre: btn.dataset.genre || "Cinema",
          rating: Number(btn.dataset.rating || 0),
          date: btn.dataset.date || "",
          theatre: btn.dataset.theatre || "CineBook Theatre",
          quote: btn.dataset.quote || "",
        });
        memModal.classList.add("open");
      });
    });

    const triggerDownload = () => {
      const slug = (currentCardMeta?.title || "movie").toLowerCase().replace(/[^a-z0-9]+/g, "-").replace(/^-|-$/g, "");
      const link = document.createElement("a");
      link.download = `cinebook-memory-${slug || "card"}.png`;
      link.href = memCanvas.toDataURL("image/png");
      link.click();
    };

    dlBtn?.addEventListener("click", () => {
      triggerDownload();
      if (shareNote) shareNote.textContent = "Downloaded 1080 × 1350 PNG Memory Card!";
    });

    shareBtn?.addEventListener("click", () => {
      memCanvas.toBlob(async (blob) => {
        if (!blob) {
          triggerDownload();
          return;
        }
        const file = new File([blob], "cinebook-memory.png", { type: "image/png" });
        if (navigator.share && navigator.canShare && navigator.canShare({ files: [file] })) {
          try {
            await navigator.share({
              files: [file],
              title: `${currentCardMeta?.title || "Movie"} — CineBook Memory`,
              text: `Watched ${currentCardMeta?.title || "a movie"} at ${currentCardMeta?.theatre || "CineBook"}!`,
            });
            if (shareNote) shareNote.textContent = "Shared Memory Card!";
            return;
          } catch (_cancel) {
            // Fall through cleanly if user dismissed native sheet or unsupported
          }
        }
        triggerDownload();
        if (shareNote) shareNote.textContent = "Direct share unavailable on this browser — downloaded PNG instead!";
      }, "image/png");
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
