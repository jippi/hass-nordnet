class NordnetPortfolioCard extends HTMLElement {
  constructor() {
    super();
    this.attachShadow({ mode: 'open' });
  }

  setConfig(config) {
    this.config = config;
    this.signature = null;
    this.render();
  }

  set hass(value) {
    this._hass = value;
    if (!this.entriesRequested && value.user?.is_admin && value.callWS) {
      this.entriesRequested = true;
      value.callWS({ type: 'config_entries/get', domain: 'nordnet' }).then(entries => {
        this.hasEntry = entries.some(entry => entry.domain === 'nordnet');
        this.signature = null;
        this.render();
      }).catch(() => { /* The settings page remains reachable from the gear. */ });
    }
    this.render();
  }

  getCardSize() { return 2; }

  render() {
    if (!this.config || !this._hass) return;
    const all = Object.values(this._hass.states).filter(s => s.attributes.nordnet_portfolio === true);
    const states = (this.config.entity ? all.filter(s => s.entity_id === this.config.entity) : all)
      .sort((a, b) => String(a.attributes.unit_of_measurement).localeCompare(String(b.attributes.unit_of_measurement)));
    const signature = JSON.stringify(states.map(s => [s.entity_id, s.state, s.attributes]));
    if (signature === this.signature) return;
    this.signature = signature;
    this.shadowRoot.innerHTML = `
      <style>
        :host{display:block;color:var(--primary-text-color)}
        ha-card{display:block;padding:10px 12px;border-radius:12px;background:var(--card-background-color);
          border:1px solid var(--ha-card-border-color,var(--divider-color));box-shadow:var(--ha-card-box-shadow,none)}
        header{display:flex;align-items:center;justify-content:space-between;gap:8px;min-height:26px}
        h2{margin:0;font-family:inherit;font-weight:500;font-size:16px;line-height:22px}
        .stamp{color:var(--secondary-text-color);font-size:11px}
        .portfolio{display:flex;align-items:baseline;justify-content:space-between;gap:12px;margin-top:3px}
        .value{font-size:25px;font-weight:600;line-height:32px;font-variant-numeric:tabular-nums}
        .change{font-size:12px;text-align:right;font-variant-numeric:tabular-nums;line-height:18px}
        .positive{color:var(--success-color,#43a047)} .negative{color:var(--error-color,#db4437)}
        .muted{color:var(--secondary-text-color);font-size:12px;line-height:20px}
        button{font:inherit;color:var(--primary-color);border:0;background:transparent;cursor:pointer;
          min-height:44px;padding:0 6px;border-radius:8px;touch-action:manipulation}
        button:focus-visible{outline:2px solid var(--primary-color);outline-offset:2px}
        .connect{display:flex;justify-content:space-between;align-items:center;gap:8px}
      </style>
      <ha-card><header><h2>Nordnet</h2><span class="stamp"></span></header><main></main></ha-card>`;
    const main = this.shadowRoot.querySelector('main');
    const valid = states.filter(s => !['unknown', 'unavailable'].includes(s.state) && Number.isFinite(Number(s.state)));
    const format = (number, options = {}) => new Intl.NumberFormat('da-DK', { maximumFractionDigits: 2, ...options }).format(number);
    if (!valid.length) {
      const wrapper = document.createElement('div');
      wrapper.className = 'connect';
      const description = document.createElement('span');
      description.className = 'muted';
      const configured = states.length > 0 || this.hasEntry;
      description.textContent = configured ? 'Forbindelsen skal kontrolleres' : 'Din portefølje på ét sted';
      const button = document.createElement('button');
      button.textContent = configured ? 'Åbn forbindelse' : 'Forbind';
      button.addEventListener('click', () => {
        const path = configured ? '/config/integrations/integration/nordnet' : '/config/integrations/dashboard/add';
        const url = new URL(path, window.location.origin);
        if (!configured) url.searchParams.set('domain', 'nordnet');
        url.searchParams.set('disable_km', '');
        window.location.assign(url.href);
      });
      wrapper.append(description, button);
      main.append(wrapper);
      return;
    }
    const times = valid.map(s => Date.parse(s.attributes.updated_at)).filter(Number.isFinite);
    if (times.length) this.shadowRoot.querySelector('.stamp').textContent = 'kl. ' + new Date(Math.min(...times)).toLocaleTimeString('da-DK', { hour: '2-digit', minute: '2-digit' });
    for (const state of valid) {
      const attrs = state.attributes;
      const row = document.createElement('div');
      row.className = 'portfolio';
      const value = document.createElement('span');
      value.className = 'value';
      value.textContent = format(Number(state.state), { style: 'currency', currency: attrs.unit_of_measurement });
      const change = document.createElement('span');
      change.className = 'change';
      if (typeof attrs.daily_change === 'number' && Number.isFinite(attrs.daily_change)) {
        change.classList.add(attrs.daily_change > 0 ? 'positive' : attrs.daily_change < 0 ? 'negative' : 'muted');
        const delta = document.createElement('div');
        delta.textContent = format(attrs.daily_change, { style: 'currency', currency: attrs.unit_of_measurement, signDisplay: 'exceptZero' });
        const percent = document.createElement('div');
        percent.textContent = 'I dag' + (typeof attrs.daily_change_percent === 'number' && Number.isFinite(attrs.daily_change_percent) ? ' · ' + format(attrs.daily_change_percent, { signDisplay: 'exceptZero' }) + ' %' : '');
        change.append(delta, percent);
        change.title = 'Ændring siden morgen, korrigeret for ind- og udbetalinger. Procenten er beregnet af morgenværdien.';
      } else {
        change.classList.add('muted');
        change.textContent = 'Dagens ændring afventes';
      }
      row.append(value, change);
      main.append(row);
    }
    if (valid.length < states.length) {
      const note = document.createElement('div');
      note.className = 'muted';
      note.textContent = 'Nogle konti er midlertidigt utilgængelige';
      main.append(note);
    }
  }
}
if (!customElements.get('nordnet-portfolio-card')) customElements.define('nordnet-portfolio-card', NordnetPortfolioCard);
window.customCards = window.customCards || [];
window.customCards.push({type: 'nordnet-portfolio-card', name: 'Nordnet portfolio', description: 'Kompakt portefølje med dagens ændring'});
