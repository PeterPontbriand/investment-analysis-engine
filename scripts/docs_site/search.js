// Searches the page titles and headings in search-index.json. It needs no network service.
(function () {
  var input = document.getElementById("search-input");
  var results = document.getElementById("search-results");
  if (!input || !results) {
    return;
  }
  var base = document.documentElement.getAttribute("data-root") || "";
  var entries = null;
  var loading = null;

  function load() {
    if (!loading) {
      loading = fetch(base + "search-index.json")
        .then(function (response) {
          return response.json();
        })
        .then(function (data) {
          entries = data;
        })
        .catch(function () {
          entries = [];
        });
    }
    return loading;
  }

  function show(query) {
    results.textContent = "";
    var words = query.toLowerCase().split(/\s+/).filter(Boolean);
    if (words.length === 0) {
      return;
    }
    var matches = entries.filter(function (entry) {
      var text = (entry.page + " " + entry.heading).toLowerCase();
      return words.every(function (word) {
        return text.indexOf(word) !== -1;
      });
    });
    if (matches.length === 0) {
      var none = document.createElement("li");
      none.textContent = "No page or heading matches.";
      results.appendChild(none);
      return;
    }
    matches.slice(0, 20).forEach(function (entry) {
      var item = document.createElement("li");
      var link = document.createElement("a");
      link.href = base + entry.url;
      link.textContent = entry.heading || entry.page;
      item.appendChild(link);
      if (entry.heading) {
        var where = document.createElement("span");
        where.className = "where";
        where.textContent = " in " + entry.page;
        item.appendChild(where);
      }
      results.appendChild(item);
    });
  }

  input.addEventListener("input", function () {
    var query = input.value;
    load().then(function () {
      show(query);
    });
  });
  input.form.addEventListener("submit", function (event) {
    event.preventDefault();
  });
})();
