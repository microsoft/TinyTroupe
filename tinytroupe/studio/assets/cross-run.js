// The report also works without scripts. Keep live selections addressable in browser history.
const mode = () => document.querySelector(".cross-switch :checked");
function restoreCrossView() {
  const target = document.getElementById(location.hash.slice(1));
  const section = target?.closest(".cross-pane");
  const route = section?.closest(".cross-perspective").id || location.pathname.split("/").pop();
  const choice = [...document.querySelectorAll(".cross-switch input")].find(input => input.value === route);
  if (!choice) return;
  choice.checked = true;
  const reader = document.getElementById(route);
  const tab = section ? document.getElementById(`read-${section.id}`) : reader.querySelector(".reader-choice");
  tab.checked = true;
  for (let d = target?.closest("details"); d; d = d.parentElement?.closest("details")) d.open = true;
  if (target && target !== section) target.scrollIntoView();
}
document.addEventListener("change", event => {
  if (!event.target.matches(".cross-switch input,.reader-choice")) return;
  const route = mode().value;
  const tab = document.getElementById(route).querySelector(".reader-choice:checked");
  history.pushState(null, "", `${route}#${tab.getAttribute("aria-controls")}`);
});
window.addEventListener("hashchange", restoreCrossView);
window.addEventListener("popstate", restoreCrossView);
restoreCrossView();
