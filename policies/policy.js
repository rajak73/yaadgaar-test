/*
  Fills the policy pages from ../config.js. Text only, never HTML.
  An element with data-cfg="key" shows config value "key".
  If a value is still a [PLACEHOLDER], the placeholder stays visible on purpose.

  An element with data-lock="card_route_live" is for buyers abroad (dollars, by
  card). It ships hidden and is shown only when card_route_live is exactly true
  in config.js: a foreign card charge and a refund have both worked, and the
  provider has accepted the written description. Anything else keeps it hidden.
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
  if (C.card_route_live === true) {
    var locked = document.querySelectorAll('[data-lock="card_route_live"]');
    for (var j = 0; j < locked.length; j++) {
      locked[j].hidden = false;
    }
  }
  if (typeof C.brand_name === "string" && C.brand_name.trim() !== "") {
    document.title = document.title.replace("(AI-assisted films)", "- " + C.brand_name + " (AI-assisted films)");
  }
})();
