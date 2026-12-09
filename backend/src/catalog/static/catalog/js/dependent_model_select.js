document.addEventListener("DOMContentLoaded", () => {
  for (const dependentSelect of document.querySelectorAll(
    "select.selectfilter[data-filter-source]",
  )) {
    const source = document.getElementById(
      dependentSelect.dataset.filterSource ?? "",
    );
    if (!(source instanceof HTMLSelectElement)) {
      continue;
    }

    const fieldId = dependentSelect.id;
    const options = Array.from(dependentSelect.options, (option) => ({
      value: option.value,
      text: option.text,
      group: option.parentElement.label,
      filterValue: option.dataset.filterValue,
    }));

    const filterOptions = () => {
      const fromId = `${fieldId}_from`;
      const toId = `${fieldId}_to`;
      const matchingOptions = options.filter(
        (option) => source.value && option.filterValue === source.value,
      );
      const matchingValues = new Set(
        matchingOptions.map((option) => option.value),
      );
      const chosen = SelectBox.cache[toId].filter((option) =>
        matchingValues.has(option.value),
      );
      const chosenValues = new Set(chosen.map((option) => option.value));
      SelectBox.cache[fromId] = matchingOptions
        .filter((option) => !chosenValues.has(option.value))
        .map((option) => ({ ...option, displayed: 1 }));
      SelectBox.cache[toId] = chosen;
      SelectFilter.refresh_filtered_selects(fieldId);
      SelectFilter.refresh_filtered_warning(fieldId);
      SelectFilter.refresh_icons(fieldId);
    };

    window.addEventListener("load", () => {
      django.jQuery(source).on("change", filterOptions);
      filterOptions();
    });
  }
});
