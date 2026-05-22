import { CommonModule, DatePipe } from '@angular/common';
import { Component, DestroyRef, computed, inject, signal } from '@angular/core';
import { takeUntilDestroyed } from '@angular/core/rxjs-interop';
import { combineLatest, map } from 'rxjs';

import { ApiService } from '../../core/api.service';
import { WateringRun, WeatherDecision, Zone, ZoneIrrigationRecommendation } from '../../core/api.models';
import { UiPreferencesService } from '../../core/ui-preferences.service';
import { AreaStatusBadgeComponent } from '../../shared/area-status-badge.component';
import { ExpertSectionComponent } from '../../shared/expert-section.component';

type FilterId = 'all' | 'completed' | 'skipped' | 'failed' | 'manual' | 'scheduled';
interface HistoryRunView {
  run: WateringRun;
  repeatCount: number;
}

@Component({
  standalone: true,
  selector: 'app-history',
  imports: [CommonModule, DatePipe, AreaStatusBadgeComponent, ExpertSectionComponent],
  template: `
    <section class="page-title">
      <h2>Verlauf</h2>
      <p>Hier siehst du in verständlicher Form, was im Garten passiert ist.</p>
    </section>

    <section class="panel" *ngIf="vm$ | async as vm">
      <h3>Zusammenfassung</h3>
      <div class="card-grid">
        <article class="card"><div class="muted">Bewässerungen diese Woche</div><div class="metric">{{ vm.summary.completedThisWeek }}</div></article>
        <article class="card"><div class="muted">Gesamtminuten diese Woche</div><div class="metric">{{ vm.summary.minutesThisWeek }}</div></article>
        <article class="card"><div class="muted">Übersprungen wegen Wetter</div><div class="metric">{{ vm.summary.weatherSkipped }}</div></article>
        <article class="card"><div class="muted">Fehler</div><div class="metric">{{ vm.summary.failed }}</div></article>
      </div>
    </section>

    <section class="panel" *ngIf="vm$ | async as vm">
      <div class="section-head">
        <div>
          <h3>Ereignisse</h3>
          <p class="muted">Filtere den Verlauf nach Art des Ereignisses.</p>
        </div>
        <div class="choice-row">
          <button *ngFor="let item of filters" class="choice-pill" [class.active]="filter() === item.id" (click)="filter.set(item.id)">
            {{ item.label }}
          </button>
        </div>
      </div>

      <div class="timeline">
        <article class="timeline-item" *ngFor="let item of displayedRuns(vm.runs)">
          <div class="timeline-top">
            <strong>{{ toSentence(item.run, vm.zones) }}</strong>
            <app-area-status-badge [status]="statusForRun(item.run)" />
          </div>
          <div class="timeline-meta">
            <span>{{ eventTimestamp(item.run) | date: 'short' }}</span>
            <span>Auslöser: {{ item.run.trigger_type === 'manual' ? 'Manuell' : 'Automatisch' }}</span>
            <span *ngIf="planningReason(item.run)">Plan: {{ planningReason(item.run) }}</span>
            <span *ngIf="executionReason(item.run)">Ausführung: {{ executionReason(item.run) }}</span>
            <span *ngIf="item.repeatCount > 1">{{ item.repeatCount }} identische Stop-Ereignisse zusammengefasst.</span>
          </div>
          <app-expert-section [enabled]="expertMode()" title="Wetteranalyse" *ngIf="weatherDecisionFor(item.run) as weatherDecision">
            <div class="weather-analysis-panel">
              <div class="weather-analysis-grid">
                <div><span>Geprüft am</span><strong>{{ weatherDecision.checked_at ? (weatherDecision.checked_at | date: 'short') : 'Unbekannt' }}</strong></div>
                <div><span>Prognose</span><strong>{{ weatherFacts(item.run) }}</strong></div>
                <div><span>Entscheidung</span><strong>{{ weatherDecision.reason_human || weatherDecision.reason }}</strong></div>
              </div>
              <div class="water-balance" *ngIf="irrigationRecommendationFor(item.run) as recommendation">
                <div class="water-balance-head">
                  <div>
                    <span class="muted">Wasserbilanz</span>
                    <strong>{{ waterBalanceText(recommendation) }}</strong>
                  </div>
                  <div class="water-balance-values">
                    <span>Wetter {{ waterBalanceWeatherPercent(recommendation) }} %</span>
                    <span>Bewässerung {{ waterBalanceIrrigationPercent(recommendation) }} %</span>
                  </div>
                </div>
                <div class="water-balance-bar" aria-hidden="true">
                  <span class="water-balance-weather" [style.width.%]="waterBalanceWeatherPercent(recommendation)"></span>
                  <span class="water-balance-irrigation" [style.width.%]="waterBalanceIrrigationPercent(recommendation)"></span>
                </div>
                <p class="muted water-balance-note">
                  Geschätzter Bedarf {{ formatMm(recommendation.estimated_need_mm) }},
                  wirksamer Regen {{ formatMm(recommendation.effective_rain_mm) }},
                  Restbedarf {{ formatMm(recommendation.net_need_mm) }}.
                </p>
              </div>
            </div>
          </app-expert-section>
        </article>
      </div>
    </section>
  `,
})
export class HistoryComponent {
  private readonly api = inject(ApiService);
  private readonly destroyRef = inject(DestroyRef);
  private readonly preferences = inject(UiPreferencesService);

  readonly filter = signal<FilterId>('all');
  readonly expertMode = computed(() => this.preferences.expertMode());
  readonly filters = [
    { id: 'all' as const, label: 'Alle' },
    { id: 'completed' as const, label: 'Bewässert' },
    { id: 'skipped' as const, label: 'Übersprungen' },
    { id: 'failed' as const, label: 'Fehler' },
    { id: 'manual' as const, label: 'Manuell' },
    { id: 'scheduled' as const, label: 'Automatisch' },
  ];

  readonly vm$ = combineLatest([this.api.getRuns(), this.api.getZones()]).pipe(
    map(([runs, zones]) => ({
      runs,
      zones,
      summary: this.buildSummary(runs),
    })),
    takeUntilDestroyed(this.destroyRef)
  );

  filteredRuns(runs: WateringRun[]): WateringRun[] {
    const selected = this.filter();
    if (selected === 'all') {
      return runs;
    }
    if (selected === 'manual' || selected === 'scheduled') {
      return runs.filter((run) => run.trigger_type === selected);
    }
    return runs.filter((run) => run.status === selected);
  }

  displayedRuns(runs: WateringRun[]): HistoryRunView[] {
    const views: HistoryRunView[] = [];
    for (const run of this.filteredRuns(runs)) {
      const previous = views[views.length - 1];
      const duplicateKey = this.duplicateStopKey(run);
      if (previous && duplicateKey && this.duplicateStopKey(previous.run) === duplicateKey) {
        previous.repeatCount += 1;
        continue;
      }
      views.push({ run, repeatCount: 1 });
    }
    return views;
  }

  toSentence(run: WateringRun, zones: Zone[]): string {
    const zone = zones.find((item) => item.id === run.zone_id)?.name ?? `Bereich ${run.zone_id}`;
    if (run.status === 'completed') {
      return `${zone} wurde ${run.requested_duration_minutes} ${run.requested_duration_minutes === 1 ? 'Minute' : 'Minuten'} bewässert.`;
    }
    if (run.status === 'skipped') {
      const weatherDecision = this.weatherDecisionFor(run);
      if (this.reasonText(run).includes('Gesamtbewässerung')) {
        return `${zone} wurde einmalig wegen manueller Gesamtbewässerung übersprungen.`;
      }
      if (weatherDecision?.decision === 'skip') {
        return `${zone} wurde wegen erwarteten Regens übersprungen.`;
      }
      if (weatherDecision?.decision === 'error') {
        return `${zone} wurde wegen fehlender Wetterdaten nicht gestartet.`;
      }
      return `${zone} wurde übersprungen.`;
    }
    if (run.status === 'cancelled') {
      return `Bewässerung von ${zone} wurde manuell gestoppt.`;
    }
    if (run.status === 'failed') {
      return `Bei ${zone} ist ein Fehler aufgetreten.`;
    }
    if (run.status === 'running') {
      return `${zone} wird gerade bewässert.`;
    }
    return `Für ${zone} wurde ein Lauf vorbereitet.`;
  }

  statusForRun(run: WateringRun): 'completed' | 'skipped' | 'cancelled' | 'error' | 'watering' | 'active' {
    if (run.status === 'failed') {
      return 'error';
    }
    if (run.status === 'running') {
      return 'watering';
    }
    if (run.status === 'completed') {
      return 'completed';
    }
    if (run.status === 'skipped') {
      return 'skipped';
    }
    if (run.status === 'cancelled') {
      return 'cancelled';
    }
    return 'active';
  }

  private buildSummary(runs: WateringRun[]): { completedThisWeek: number; minutesThisWeek: number; weatherSkipped: number; failed: number } {
    const weekAgo = Date.now() - 7 * 24 * 60 * 60 * 1000;
    const thisWeek = runs.filter((run) => new Date(run.created_at).getTime() >= weekAgo);
    return {
      completedThisWeek: thisWeek.filter((run) => run.status === 'completed').length,
      minutesThisWeek: thisWeek
        .filter((run) => run.status === 'completed')
        .reduce((sum, run) => sum + run.requested_duration_minutes, 0),
      weatherSkipped: thisWeek.filter((run) => this.isWeatherSkipped(run)).length,
      failed: thisWeek.filter((run) => run.status === 'failed').length,
    };
  }

  private isWeatherSkipped(run: WateringRun): boolean {
    if (run.status !== 'skipped') {
      return false;
    }
    const decision = this.weatherDecisionFor(run);
    if (decision?.decision === 'skip' || decision?.decision === 'error') {
      return true;
    }
    const reason = `${this.reasonText(run)} ${decision?.reason ?? ''} ${decision?.reason_human ?? ''}`.toLowerCase();
    return reason.includes('wetter') || reason.includes('regen') || reason.includes('adaptive irrigation');
  }

  weatherDecisionFor(run: WateringRun): WeatherDecision | null {
    return run.weather_decisions[0] ?? null;
  }

  eventTimestamp(run: WateringRun): string {
    return run.finished_at ?? run.started_at ?? run.scheduled_for ?? run.created_at;
  }

  weatherFacts(run: WateringRun): string {
    const decision = this.weatherDecisionFor(run);
    if (!decision) {
      return 'Keine Wetterdaten';
    }
    const probability =
      decision.precipitation_probability_max === null || decision.precipitation_probability_max === undefined
        ? 'unbekannt'
        : `${Math.round(decision.precipitation_probability_max)} %`;
    const precipitation =
      decision.precipitation_sum_mm === null || decision.precipitation_sum_mm === undefined
        ? 'unbekannt'
        : `${decision.precipitation_sum_mm.toFixed(1).replace('.', ',')} mm`;
    return `${probability} · ${precipitation}`;
  }

  planningReason(run: WateringRun): string | null {
    const text = run.planning_reason ?? run.reason ?? null;
    if (!text) {
      return null;
    }
    return this.userFacingReason(text, 'planning');
  }

  executionReason(run: WateringRun): string | null {
    const text = run.execution_reason ?? this.weatherDecisionFor(run)?.reason_human ?? null;
    if (!text) {
      return null;
    }
    const readable = this.userFacingReason(text, 'execution');
    return readable === this.planningReason(run) ? null : readable;
  }

  irrigationRecommendationFor(run: WateringRun): ZoneIrrigationRecommendation | null {
    return this.weatherDecisionFor(run)?.irrigation_recommendation ?? null;
  }

  waterBalanceWeatherPercent(recommendation: ZoneIrrigationRecommendation): number {
    return this.waterBalancePercent(recommendation.effective_rain_mm, recommendation.estimated_need_mm);
  }

  waterBalanceIrrigationPercent(recommendation: ZoneIrrigationRecommendation): number {
    return Math.max(0, 100 - this.waterBalanceWeatherPercent(recommendation));
  }

  waterBalanceText(recommendation: ZoneIrrigationRecommendation): string {
    const weather = this.waterBalanceWeatherPercent(recommendation);
    const irrigation = this.waterBalanceIrrigationPercent(recommendation);
    return `${weather} % Wetter, ${irrigation} % Bewässerung`;
  }

  formatMm(value: number): string {
    return `${value.toFixed(1).replace('.', ',')} mm`;
  }

  private reasonText(run: WateringRun): string {
    return [run.planning_reason, run.execution_reason, run.reason].filter(Boolean).join(' ');
  }

  private userFacingReason(text: string, mode: 'planning' | 'execution'): string {
    const normalized = text.trim();
    if (!normalized) {
      return '';
    }
    if (normalized === 'planned by scheduler') {
      return 'Fester Zeitplan hat den Lauf vorbereitet.';
    }
    if (normalized === 'manual watering run started') {
      return 'Manueller Start wurde ausgeführt.';
    }
    if (normalized === 'watering run started') {
      return 'Bewässerung wurde gestartet.';
    }
    if (normalized.startsWith('zone profile adjusted duration:')) {
      return this.formatGermanReasonText(normalized.replace('zone profile adjusted duration:', '').trim());
    }
    if (normalized.startsWith('zone profile overrides rain skip:')) {
      return this.formatGermanReasonText(normalized.replace('zone profile overrides rain skip:', 'Zonenprofil überstimmt Regen-Stopp:').trim());
    }
    if (normalized.startsWith('zone profile skip:')) {
      return this.formatGermanReasonText(normalized.replace('zone profile skip:', 'Zonenprofil pausiert Lauf:').trim());
    }
    if (normalized.startsWith('adaptive irrigation:')) {
      const adaptiveText = normalized.replace('adaptive irrigation:', '').trim().replaceAll('Laeufen', 'Läufen');
      const match = adaptiveText.match(/^Adaptiver Lauf geplant: (\d+) Minuten im Fenster ([0-9:]+)\./);
      if (match) {
        return `Adaptive Regel hat ${match[1]} Minuten im Fenster ${match[2]} geplant.`;
      }
      return this.formatGermanReasonText(adaptiveText);
    }
    if (normalized === 'winter mode activated') {
      return 'Winterbetrieb wurde aktiviert.';
    }
    if (normalized === 'stop requested via api') {
      return 'Stopp wurde über die App ausgelöst.';
    }
    if (normalized === 'emergency stop requested via api') {
      return 'Safety-Stop wurde über die App ausgelöst.';
    }
    if (normalized === 'zone missing') {
      return 'Der Bereich wurde nicht gefunden.';
    }
    if (normalized === 'zone inactive or missing') {
      return 'Der Bereich ist inaktiv oder wurde nicht gefunden.';
    }
    return this.formatGermanReasonText(mode === 'planning' ? normalized : normalized);
  }

  private formatGermanReasonText(text: string): string {
    return text
      .replace(
        /Der automatische Lauf wird von (\d+) auf \1 Minuten gesetzt\./g,
        'Der automatische Lauf bleibt bei $1 Minuten.'
      )
      .replaceAll('Laeufen', 'Läufen')
      .replace(/\b(\d+)\.(\d+)(?=\s*mm\b)/g, '$1,$2');
  }

  private waterBalancePercent(part: number, total: number): number {
    if (!Number.isFinite(total) || total <= 0) {
      return 0;
    }
    return Math.max(0, Math.min(100, Math.round((part / total) * 100)));
  }

  private duplicateStopKey(run: WateringRun): string | null {
    if (run.status !== 'cancelled' || !run.stop_requested || !run.finished_at) {
      return null;
    }
    return [
      run.zone_id,
      run.trigger_type,
      run.execution_reason ?? run.reason ?? '',
      run.finished_at,
      run.scheduled_for ?? '',
      run.requested_duration_minutes,
    ].join('|');
  }
}
