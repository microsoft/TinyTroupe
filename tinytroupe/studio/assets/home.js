document.addEventListener("submit", async event => {
  const form = event.target;
  event.preventDefault();
  const button = form.querySelector("button");
  button.disabled = true;
  let message = form.querySelector("[role=alert]");
  if (!message) {
    message = document.createElement("p");
    message.setAttribute("role", "alert");
    form.append(message);
  }
  message.textContent = "";
  try {
    const response = await fetch(form.dataset.action, {method: "POST", headers: {"Content-Type": "application/json"},
      body: JSON.stringify(Object.fromEntries(new FormData(form)))});
    const value = await response.json();
    if (!response.ok) throw Error(value.error);
    location.assign(value.url);
  } catch (error) {
    message.textContent = error.message;
    button.disabled = false;
  }
});
