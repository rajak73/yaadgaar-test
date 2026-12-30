/*
  Fills the policy pages from ../config.js. Text only, never HTML.
  An element with data-cfg="key" shows config value "key".
  If a value is still a [PLACEHOLDER], the placeholder stays visible on purpose.
*/
(function () {
  "use strict";
  var C = window.KIT_CONFIG || {};
  var nodes = document.querySelectorAll("[data-cfg]");
  for (var i = 0; i < nodes.length; i++) {
    var value = C[nodes[i].getAttribute("data-cfg")];
    if (typeof value === "string" && value.trim() !== "") {
      nodes[i].textContent = value;
    }
  }
  if (typeof C.brand_name === "string" && C.brand_name.trim() !== "") {
    document.title = document.title.replace("(AI-assisted films)", "- " + C.brand_name + " (AI-assisted films)");
  }
})();
