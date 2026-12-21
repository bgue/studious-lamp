// The fill page of /web/forms (V3-F3): builds the SurveyJS model from the JSON block, sends the
// answers. The browser only helps the person; the server validates. No eval, no innerHTML, no
// inline handler; the renderer gets plain text only (no onTextMarkdown handler is ever added).
"use strict";
(function () {
  var form = document.getElementById("fill-form");
  var block = document.getElementById("form-model");
  var host = document.getElementById("survey");
  var answersField = document.getElementById("answers_json");
  var draftField = document.getElementById("draft_id");
  var subjectField = document.getElementById("subject_id"); // the record the form is about, if any
  var signatures = document.getElementById("signatures"); // drawn by signature.js, one hidden input each
  var status = document.getElementById("fill-status");
  var meta = document.querySelector('meta[name="csrf-token"]');
  if (!form || !block || !host || !window.SurveyUI) {
    return;
  }
  var csrf = meta ? meta.getAttribute("content") : "";
  var noted = form.getAttribute("data-format") === "1"; // format 1 answers carry a note key
  var survey = new window.SurveyUI.Model(JSON.parse(block.textContent));
  survey.mode = "edit";
  survey.showCompletedPage = false;

  function say(text, bad) {
    status.textContent = text;
    status.className = bad ? "tl-status tl-fill-bad" : "tl-status";
  }

  function saved() {
    var out = {};
    JSON.parse(answersField.value || "[]").forEach(function (a) {
      out[a.q] = a.value;
    });
    return out;
  }

  function signatureInputs() {
    return signatures ? Array.prototype.slice.call(signatures.querySelectorAll("input[data-signature-q]")) : [];
  }

  // A required signature that was not used yet blocks Send (the server checks it again).
  function unsigned() {
    return signatureInputs().some(function (i) {
      return i.getAttribute("data-required") === "1" && !i.value;
    });
  }

  function answers() {
    var data = survey.data;
    var out = [];
    var drawn = {};
    signatureInputs().forEach(function (i) {
      drawn[i.getAttribute("data-signature-q")] = i.value;
    });
    Object.keys(data).forEach(function (q) {
      if (Object.prototype.hasOwnProperty.call(drawn, q)) {
        return; // a signature is what the pad kept, not what the saved draft held
      }
      var v = data[q];
      if (v === undefined || v === null || v === "" || (Array.isArray(v) && v.length === 0)) {
        return;
      }
      var question = survey.getQuestionByName(q);
      if (question && question.inputType === "number" && typeof v === "string" && v.trim() !== "" && !isNaN(Number(v))) {
        v = Number(v); // the server takes a number for a number question, not its text
      }
      var entry = { q: q, value: v };
      if (noted) {
        entry.note = null;
      }
      out.push(entry);
    });
    Object.keys(drawn).forEach(function (q) {
      if (drawn[q]) {
        var entry = { q: q, value: drawn[q] };
        if (noted) {
          entry.note = null;
        }
        out.push(entry);
      }
    });
    return out;
  }

  function text_of(html) {
    return new DOMParser().parseFromString(html, "text/html").body.textContent.trim();
  }

  function send(url, onDone) {
    answersField.value = JSON.stringify(answers());
    var body = new URLSearchParams();
    body.set("csrf", csrf);
    body.set("draft_id", draftField.value);
    body.set("subject_id", subjectField ? subjectField.value : "");
    body.set("answers_json", answersField.value);
    fetch(url, {
      method: "POST",
      credentials: "same-origin",
      headers: { "X-CSRF-Token": csrf, "Content-Type": "application/x-www-form-urlencoded" },
      body: body.toString(),
    })
      .then(function (response) {
        return response.text().then(function (html) {
          onDone(response, html);
        });
      })
      .catch(function () {
        say("! the form could not be sent; check the connection and try again", true);
      });
  }

  function sendNow() {
    if (unsigned()) {
      say("! draw your signature and press Use before sending", true);
      return;
    }
    say("Sending", false);
    send(form.getAttribute("action"), function (response, html) {
      if (response.redirected) {
        window.location.assign(response.url);
      } else {
        say(text_of(html), true);
      }
    });
  }

  survey.onCompleting.add(function (_sender, options) {
    options.allow = false; // stay on the page until the server has answered
    sendNow();
  });

  if (survey.getAllQuestions().length === 0) {
    // a form of signatures alone has nothing for SurveyJS to complete: its own Send button
    var only = document.createElement("button");
    only.setAttribute("type", "button");
    only.setAttribute("class", "tl-btn");
    only.textContent = "Send";
    only.addEventListener("click", sendNow);
    form.insertBefore(only, status);
  }

  var save = document.getElementById("save-draft");
  if (save) {
    save.addEventListener("click", function () {
      send(form.getAttribute("data-draft-url"), function (response, html) {
        var id = response.headers.get("X-Draft-Id");
        if (response.ok && id) {
          draftField.value = id;
          say(text_of(html), false);
        } else {
          say(text_of(html), true);
        }
      });
    });
  }

  survey.data = saved();
  survey.render(host);
})();
