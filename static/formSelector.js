// A compact, keyboard-accessible selector for battle-distinct cached forms.
window.createFormSelector = function (pokemon, onChange) {
  const forms = pokemon.battle_forms || [];
  if (forms.length < 2) return null;
  const current = forms.find(f => f.key === pokemon.name || f.key === pokemon.key);
  const chosenKey = pokemon.name || pokemon.key;
  const wrap = document.createElement('div');
  wrap.className = 'form-selector';
  const label = document.createElement('label');
  label.textContent = 'Battle form';
  const select = document.createElement('select');
  select.setAttribute('aria-label', 'Battle form');
  const choices = forms.slice();
  if (!current) {
    // Exact cosmetic links keep their artwork/name; they do not become a
    // falsely battle-distinct choice in the generated list.
    choices.unshift({key: chosenKey, display_name: pokemon.display_name,
      types: pokemon.types, stats: pokemon.stats, cosmetic: true});
  }
  choices.forEach(form => {
    const option = document.createElement('option');
    option.value = form.key;
    option.textContent = form.display_name + (form.cosmetic ? ' (same battle data)' : '');
    select.appendChild(option);
  });
  select.value = chosenKey;
  select.addEventListener('change', () => onChange(select.value));
  label.appendChild(select);
  wrap.appendChild(label);
  const detail = document.createElement('small');
  detail.textContent = 'Types / base stats: ' + forms.map(f =>
    f.display_name + ' — ' + f.types.join(' / ') + ' · total ' + f.stats.total).join('  |  ');
  wrap.appendChild(detail);
  return wrap;
};
