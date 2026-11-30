// Rotating cartoon model on the home page (drawing code in mol.js). Without
// JavaScript or WebGL, or until the mesh arrives, the still picture stays visible.
(function () {
  "use strict";
  var figure = document.querySelector(".viewer");
  if (!figure || !window.fetch || !window.createMolecule) return;
  var stage = figure.querySelector(".stage");
  var canvas = figure.querySelector("canvas");
  var button = figure.querySelector("button");
  var still = window.matchMedia("(prefers-reduced-motion: reduce)");
  var playing = !still.matches;
  var visible = true;
  var molecule, angle = 0, last = 0, frame = 0;

  function draw() {
    molecule.draw(angle, "spin");
  }

  function resize() {
    var ratio = Math.min(window.devicePixelRatio || 1, 2);
    canvas.width = canvas.height = Math.round(stage.clientWidth * ratio);
    draw();
  }

  function tick(now) {
    frame = 0;
    if (!playing || !visible || document.hidden) return;
    // About 30 frames per second; one turn takes 40 seconds.
    if (now - last >= 32) {
      angle += Math.min(now - last, 100) * (2 * Math.PI / 40000);
      last = now;
      draw();
    }
    frame = window.requestAnimationFrame(tick);
  }

  function run() {
    button.textContent = playing ? button.dataset.pause : button.dataset.play;
    if (!frame && playing && visible && !document.hidden) {
      last = performance.now();
      frame = window.requestAnimationFrame(tick);
    }
  }

  fetch(figure.dataset.structure)
    .then(function (response) {
      if (!response.ok) throw new Error(response.status);
      return response.arrayBuffer();
    })
    .then(function (buffer) {
      molecule = window.createMolecule(canvas, buffer);
      if (!molecule) return;
      figure.classList.add("live");
      button.hidden = false;
      button.addEventListener("click", function () { playing = !playing; run(); });
      // If the browser drops the graphics context, go back to the still picture.
      canvas.addEventListener("webglcontextlost", function () {
        playing = false;
        button.hidden = true;
        figure.classList.remove("live");
      });
      document.addEventListener("visibilitychange", run);
      window.addEventListener("resize", resize);
      if (window.IntersectionObserver) {
        new IntersectionObserver(function (entries) {
          visible = entries[0].isIntersecting;
          run();
        }).observe(stage);
      }
      still.addEventListener && still.addEventListener("change", function () {
        playing = !still.matches;
        run();
      });
      resize();
      run();
    })
    .catch(function () { /* keep the still picture */ });
})();
