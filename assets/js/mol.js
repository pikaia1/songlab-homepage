// Draws a packed cartoon mesh (see pack() in tools/fetch_structures.py) with WebGL.
// Used by the home page viewer and, in headless Chrome, to make the still pictures.
(function () {
  "use strict";

  var VERTEX = [
    "attribute vec3 position, normal, colour;",
    "uniform float angle, unit, scale, radius;",
    "varying vec3 vNormal, vColour;",
    "varying float vNear;",
    "void main() {",
    "  float c = cos(angle), s = sin(angle);",
    "  mat3 turn = mat3(c, 0.0, -s,  0.0, 1.0, 0.0,  s, 0.0, c);",
    "  vec3 p = turn * (position * unit);",
    "  vNormal = turn * normal;",
    "  vColour = colour;",
    "  vNear = clamp(p.z / radius * 0.5 + 0.5, 0.0, 1.0);",
    "  gl_Position = vec4(p.xy * scale, -p.z / (radius * 1.05), 1.0);",
    "}"
  ].join("\n");

  var FRAGMENT = [
    "precision mediump float;",
    "uniform vec3 night;",
    "varying vec3 vNormal, vColour;",
    "varying float vNear;",
    "void main() {",
    "  vec3 n = normalize(vNormal);",
    "  if (n.z < 0.0) n = -n;",
    "  vec3 light = normalize(vec3(-0.4, 0.55, 0.75));",
    "  float diffuse = max(dot(n, light), 0.0);",
    "  float shine = pow(max(reflect(-light, n).z, 0.0), 28.0);",
    "  vec3 lit = vColour * (0.38 + 0.66 * diffuse) + vec3(0.16 * shine);",
    "  gl_FragColor = vec4(mix(night, lit, 0.5 + 0.5 * vNear), 1.0);",
    "}"
  ].join("\n");

  var NIGHT = [23 / 255, 23 / 255, 33 / 255];

  // Returns {draw(angle, fit)}, or null if WebGL is unavailable. fit "spin" leaves room
  // for a full turn; "still" fills the picture with the starting view.
  window.createMolecule = function (canvas, buffer, keep) {
    var gl = canvas.getContext("webgl", { antialias: true, preserveDrawingBuffer: !!keep });
    if (!gl) return null;
    var head = new DataView(buffer);
    if (head.getUint32(0, true) !== 0x314c4f4d) throw new Error("not a mesh file");
    var count = head.getUint32(4, true);
    var unit = head.getFloat32(8, true);
    var extent = [12, 16, 20].map(function (o) { return head.getFloat32(o, true); });
    var swing = head.getFloat32(24, true);

    function shader(type, source) {
      var s = gl.createShader(type);
      gl.shaderSource(s, source);
      gl.compileShader(s);
      return s;
    }
    var program = gl.createProgram();
    gl.attachShader(program, shader(gl.VERTEX_SHADER, VERTEX));
    gl.attachShader(program, shader(gl.FRAGMENT_SHADER, FRAGMENT));
    gl.linkProgram(program);
    if (!gl.getProgramParameter(program, gl.LINK_STATUS)) return null;
    gl.useProgram(program);

    var attributes = [
      { name: "position", type: gl.SHORT, bytes: 2, normalised: false },
      { name: "normal", type: gl.BYTE, bytes: 1, normalised: true },
      { name: "colour", type: gl.UNSIGNED_BYTE, bytes: 1, normalised: true }
    ];
    attributes.forEach(function (a) {
      a.index = gl.getAttribLocation(program, a.name);
      gl.enableVertexAttribArray(a.index);
    });

    function upload(target, start, length) {
      var b = gl.createBuffer();
      gl.bindBuffer(target, b);
      gl.bufferData(target, new Uint8Array(buffer, start, length), gl.STATIC_DRAW);
      return b;
    }
    function padded(n) { return Math.ceil(n / 4) * 4; }

    var pieces = [], offset = 28;
    for (var i = 0; i < count; i++) {
      var vertices = head.getUint32(offset, true), indices = head.getUint32(offset + 4, true);
      offset += 8;
      var piece = { length: indices, buffers: [] };
      attributes.forEach(function (a) {
        var length = 3 * vertices * a.bytes;
        piece.buffers.push(upload(gl.ARRAY_BUFFER, offset, length));
        offset += padded(length);
      });
      piece.elements = upload(gl.ELEMENT_ARRAY_BUFFER, offset, 2 * indices);
      offset += padded(2 * indices);
      pieces.push(piece);
    }

    function uniform(name) { return gl.getUniformLocation(program, name); }
    var angleAt = uniform("angle"), scaleAt = uniform("scale");
    gl.uniform1f(uniform("unit"), unit);
    gl.uniform1f(uniform("radius"), Math.max(swing, extent[2]));
    gl.uniform3fv(uniform("night"), NIGHT);
    gl.enable(gl.DEPTH_TEST);
    gl.clearColor(0, 0, 0, 0);

    return {
      draw: function (angle, fit) {
        var wide = fit === "still" ? extent[0] : swing;
        gl.viewport(0, 0, canvas.width, canvas.height);
        gl.clear(gl.COLOR_BUFFER_BIT | gl.DEPTH_BUFFER_BIT);
        gl.uniform1f(angleAt, angle);
        gl.uniform1f(scaleAt, 0.96 / Math.max(wide, extent[1]));
        pieces.forEach(function (piece) {
          attributes.forEach(function (a, k) {
            gl.bindBuffer(gl.ARRAY_BUFFER, piece.buffers[k]);
            gl.vertexAttribPointer(a.index, 3, a.type, a.normalised, 0, 0);
          });
          gl.bindBuffer(gl.ELEMENT_ARRAY_BUFFER, piece.elements);
          gl.drawElements(gl.TRIANGLES, piece.length, gl.UNSIGNED_SHORT, 0);
        });
      }
    };
  };
})();
