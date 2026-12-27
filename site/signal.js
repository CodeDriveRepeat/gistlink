"use strict";
const loss = document.getElementById("loss");
const lossValue = document.getElementById("loss-value");
const survival = document.getElementById("survival");
const packets = document.getElementById("packets");
for (let i = 0; i < 36; i++) {
  const packet = document.createElement("span");
  packet.className = "packet";
  packets.appendChild(packet);
}
function updateLink() {
  const probability = Number(loss.value) / 100;
  lossValue.value = `${loss.value}%`;
  survival.textContent = `${((1 - probability ** 6) * 100).toFixed(2)}%`;
  const dropped = Math.round(probability * packets.children.length);
  for (let i = 0; i < packets.children.length; i++) {
    packets.children[i].classList.toggle("dropped", (i * 13) % 36 < dropped);
  }
}
loss.addEventListener("input", updateLink);
updateLink();
