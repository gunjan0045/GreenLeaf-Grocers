const posApp = document.querySelector("#pos-app");

if (posApp) {
  const products = JSON.parse(posApp.dataset.products);
  const initialRows = JSON.parse(posApp.dataset.initialCart);
  const cart = new Map();
  const searchInput = document.querySelector("#product-search");
  const results = document.querySelector("#search-results");
  const cartItems = document.querySelector("#cart-items");
  const cartEmpty = document.querySelector("#cart-empty");
  const cartCount = document.querySelector("#cart-count");
  const discountInput = document.querySelector("#discount");
  const discountError = document.querySelector("#discount-error");
  const billingMessage = document.querySelector("#billing-message");
  const form = document.querySelector("#checkout-form");

  for (const [productIdValue, quantityValue] of initialRows) {
    const productId = Number(productIdValue);
    const quantity = Number(quantityValue);
    const product = products.find((item) => item.product_id === productId);
    if (product && Number.isInteger(quantity) && quantity > 0) {
      cart.set(productId, Math.min(quantity, product.stock_qty));
    }
  }

  function amount(value) {
    return new Intl.NumberFormat("en-IN", {
      style: "currency",
      currency: "INR",
      minimumFractionDigits: 2,
      maximumFractionDigits: 2,
    }).format(Number(value) || 0);
  }

  function addProduct(productId) {
    const product = products.find((item) => item.product_id === productId);
    if (!product || product.stock_qty < 1) return;
    cart.set(productId, Math.min(product.stock_qty, (cart.get(productId) || 0) + 1));
    billingMessage.hidden = true;
    renderCart();
  }

  function renderSearch() {
    const query = searchInput.value.trim().toLowerCase();
    const matching = products
      .filter((product) => `${product.name} ${product.category}`.toLowerCase().includes(query))
      .slice(0, 10);
    results.replaceChildren();
    if (!matching.length) {
      const empty = document.createElement("p");
      empty.className = "pos-search-empty";
      empty.textContent = "No products match that search.";
      results.append(empty);
      return;
    }

    for (const product of matching) {
      const button = document.createElement("button");
      button.type = "button";
      button.className = "pos-product-option";
      button.disabled = product.stock_qty < 1;

      const details = document.createElement("span");
      details.className = "pos-product-details";
      const name = document.createElement("strong");
      name.textContent = product.name;
      const category = document.createElement("small");
      category.textContent = `${product.category} · ${product.stock_qty} in stock`;
      details.append(name, category);

      const price = document.createElement("span");
      price.className = "pos-product-price";
      price.textContent = amount(product.unit_price);
      const addIcon = document.createElement("i");
      addIcon.className = "bi bi-plus-circle-fill";
      addIcon.setAttribute("aria-hidden", "true");
      button.append(details, price, addIcon);
      button.addEventListener("click", () => addProduct(product.product_id));
      results.append(button);
    }
  }

  function updateSummary() {
    const subtotalCents = [...cart.entries()].reduce((sum, [productId, quantity]) => {
      const product = products.find((item) => item.product_id === productId);
      return sum + Math.round(Number(product.unit_price) * 100) * quantity;
    }, 0);
    const rawDiscount = Number(discountInput.value || 0);
    const discountCents = Math.round(rawDiscount * 100);
    const discountIsInvalid = !Number.isFinite(rawDiscount) || rawDiscount < 0 || discountCents > subtotalCents;
    document.querySelector("#cart-subtotal").textContent = amount(subtotalCents / 100);
    document.querySelector("#cart-total").textContent = amount(Math.max(0, subtotalCents - discountCents) / 100);
    discountError.hidden = !discountIsInvalid;
    return { subtotalCents, discountIsInvalid };
  }

  function renderCart() {
    cartItems.replaceChildren();
    cartEmpty.hidden = cart.size > 0;
    let itemCount = 0;
    for (const [productId, quantity] of cart) {
      const product = products.find((item) => item.product_id === productId);
      if (!product) continue;
      itemCount += quantity;

      const row = document.createElement("article");
      row.className = "pos-cart-row";
      const info = document.createElement("div");
      info.className = "pos-cart-info";
      const name = document.createElement("strong");
      name.textContent = product.name;
      const stock = document.createElement("small");
      stock.textContent = `${amount(product.unit_price)} each · ${product.stock_qty} in stock`;
      info.append(name, stock);

      const controls = document.createElement("div");
      controls.className = "pos-cart-controls";
      const quantityInput = document.createElement("input");
      quantityInput.type = "number";
      quantityInput.name = "quantity";
      quantityInput.min = "1";
      quantityInput.max = String(product.stock_qty);
      quantityInput.step = "1";
      quantityInput.value = String(quantity);
      quantityInput.className = "form-control pos-quantity";
      quantityInput.setAttribute("aria-label", `Quantity for ${product.name}`);
      quantityInput.addEventListener("change", () => {
        const nextQuantity = Number(quantityInput.value);
        if (!Number.isInteger(nextQuantity) || nextQuantity < 1) {
          cart.delete(productId);
        } else {
          cart.set(productId, Math.min(product.stock_qty, nextQuantity));
        }
        renderCart();
      });

      const lineTotal = document.createElement("strong");
      lineTotal.className = "pos-line-total";
      lineTotal.textContent = amount(Number(product.unit_price) * quantity);
      const removeButton = document.createElement("button");
      removeButton.type = "button";
      removeButton.className = "pos-remove";
      removeButton.setAttribute("aria-label", `Remove ${product.name}`);
      removeButton.title = `Remove ${product.name}`;
      removeButton.innerHTML = '<i class="bi bi-trash3" aria-hidden="true"></i>';
      removeButton.addEventListener("click", () => {
        cart.delete(productId);
        renderCart();
      });
      const productIdInput = document.createElement("input");
      productIdInput.type = "hidden";
      productIdInput.name = "product_id";
      productIdInput.value = String(productId);
      controls.append(productIdInput, quantityInput, lineTotal, removeButton);
      row.append(info, controls);
      cartItems.append(row);
    }
    cartCount.textContent = `${itemCount} ${itemCount === 1 ? "item" : "items"}`;
    updateSummary();
  }

  searchInput.addEventListener("input", renderSearch);
  searchInput.addEventListener("keydown", (event) => {
    if (event.key === "Enter") event.preventDefault();
  });
  document.addEventListener("keydown", (event) => {
    if (event.key !== "/" || event.ctrlKey || event.metaKey || event.altKey) return;
    const activeTag = document.activeElement?.tagName;
    if (activeTag === "INPUT" || activeTag === "TEXTAREA" || document.activeElement?.isContentEditable) return;
    event.preventDefault();
    searchInput.focus();
  });
  discountInput.addEventListener("input", updateSummary);
  form.addEventListener("submit", (event) => {
    const { subtotalCents, discountIsInvalid } = updateSummary();
    if (!cart.size || subtotalCents < 1) {
      event.preventDefault();
      billingMessage.textContent = "Add at least one product to the bill.";
      billingMessage.hidden = false;
    } else if (discountIsInvalid) {
      event.preventDefault();
      billingMessage.textContent = "Check the discount amount before completing the bill.";
      billingMessage.hidden = false;
    }
  });

  renderSearch();
  renderCart();
}