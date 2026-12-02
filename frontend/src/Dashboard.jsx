import React, { useEffect, useLayoutEffect, useRef, useState } from 'react';
import Lenis from 'lenis';
import { gsap } from 'gsap';
import { ScrollTrigger } from 'gsap/ScrollTrigger';
import { AnimatePresence, motion, useReducedMotion } from 'motion/react';
import {
  ArrowDown, ArrowRight, ArrowUpRight, ChartNoAxesColumn, CircleCheck, ClipboardList, CloudUpload,
  FileCode2, GitBranch, GraduationCap, History, Layers3, PackageCheck, Workflow,
} from 'lucide-react';
import AnimatedContent from './components/AnimatedContent.jsx';
import CountUp from './components/CountUp.jsx';
import { experiments, fields, modelName, repository, requestJson, resources } from './dashboard-data.js';


const pipeline = [
  ['Checkout', GitBranch], ['Test', CircleCheck], ['Train', ChartNoAxesColumn],
  ['Quality gate', ClipboardList], ['Publish', PackageCheck], ['Deploy', CloudUpload], ['Verify', Workflow],
];
const splitNames = [['fit', 'Fit'], ['validation', 'Validation'], ['test', 'Test']];
const number = new Intl.NumberFormat('en-US');
const statusText = { loading: 'Checking model', ready: 'Model ready', unavailable: 'Model unavailable', offline: 'API offline' };
const entrance = { initial: { opacity: 0, y: 8 }, animate: { opacity: 1, y: 0 }, exit: { opacity: 0, y: -6 } };

function useModel() {
  const [state, setState] = useState({ status: 'loading', info: null });
  useEffect(() => {
    let disposed = false;
    let timer;
    let info = null;
    async function poll() {
      try {
        const response = await fetch('/health', { cache: 'no-store', signal: AbortSignal.timeout(4000) });
        const health = await response.json();
        if (!disposed) {
          if (!health.model_ready) {
            info = null;
            setState({ status: 'unavailable', info: null });
          } else if (response.ok) {
            if (info?.run_id !== health.run_id || !info) {
              const details = await requestJson('/model/info');
              info = details.status === 'loaded' ? details : null;
            }
            if (!disposed) setState({ status: 'ready', info });
          } else {
            setState({ status: 'offline', info: null });
          }
        }
      } catch {
        info = null;
        if (!disposed) setState({ status: 'offline', info: null });
      } finally {
        if (!disposed) timer = window.setTimeout(poll, 12000);
      }
    }
    poll();
    return () => { disposed = true; window.clearTimeout(timer); };
  }, []);
  return state;
}

function TrainingChart({ info }) {
  const plot = useRef(null);
  const reduced = useReducedMotion();
  const counts = info?.split_counts;
  const total = counts ? splitNames.reduce((sum, [key]) => sum + (counts[key] ?? 0), 0) : 0;
  const ticks = total && Math.max(...Object.values(counts)) / total > 0.6
    ? [100, 75, 50, 25, 0] : [60, 40, 20, 0];

  useLayoutEffect(() => {
    if (reduced || !total) return;
    const context = gsap.context(() => {
      gsap.from('.data-bar', {
        scaleY: 0, opacity: 0.55, duration: 0.84, stagger: 0.1,
        delay: 0.18, ease: 'power3.out', clearProps: 'transform,opacity',
      });
    }, plot);
    return () => context.revert();
  }, [info?.run_id, reduced, total]);

  return (
    <figure className="training-chart" aria-labelledby="chart-title" data-intro>
      <figcaption className="chart-head">
        <div><Layers3 /><span id="chart-title">Training data</span></div>
        <span className="chart-total">{total ? number.format(total) + ' records' : 'No model data'}</span>
      </figcaption>
      <div className="chart-body" ref={plot}>
        <div className="chart-axis" aria-hidden="true">
          {ticks.map(tick => <span key={tick}>{tick}%</span>)}
        </div>
        <div className="chart-columns">
          <div className="chart-grid" aria-hidden="true">{ticks.map(tick => <i key={tick} />)}</div>
          {splitNames.map(([key, label]) => {
            const count = counts?.[key];
            return (
              <div className={'chart-column ' + key} key={key}>
                <div className="bar-space">
                  {total > 0 && <div className="data-bar" style={{ blockSize: (count ?? 0) / total * 10000 / ticks[0] + '%' }} />}
                </div>
                <div className="column-caption">
                  <strong>{count == null ? '—' : number.format(count)}</strong>
                  <span>{label}</span>
                </div>
              </div>
            );
          })}
        </div>
      </div>
    </figure>
  );
}

function Metrics({ info }) {
  return (
    <section className="metrics" aria-label="Model evaluation" data-intro>
      {[
        ['Accuracy', 'accuracy', 'Correct predictions'],
        ['F1 score', 'f1', 'Placed class'],
        ['ROC AUC', 'roc_auc', 'Class separation'],
      ].map(([label, key, description]) => (
        <div className="metric" key={key}>
          <span>{label}</span>
          <strong>{Number.isFinite(info?.metrics?.[key])
            ? <CountUp value={100 * info.metrics[key]} digits={1} suffix="%" /> : '—'}</strong>
          <small>{description}</small>
        </div>
      ))}
      <div className="metric metric-model">
        <span>Selected model</span>
        <strong>{modelName(info?.model_type)}</strong>
        <small>{info?.run_id ? <>Run <code>{info.run_id.slice(0, 8)}</code></> : 'Awaiting model'}</small>
      </div>
    </section>
  );
}

function PredictionResult({ result }) {
  const percentage = result ? Math.round(result.probability_placed * 100) : 0;
  const outside = result?.outside_training_range?.map(name => fields.find(field => field.name === name)?.label || name);
  const reduced = useReducedMotion();

  return (
    <section className="card estimate" aria-labelledby="estimate-heading">
      <div className="panel-kicker"><ChartNoAxesColumn /><h3 id="estimate-heading">Placement estimate</h3></div>
      <div className="estimate-content" aria-live="polite" aria-atomic="true">
        <AnimatePresence mode="wait" initial={false}>
          {result ? (
            <motion.div key={result.id} {...entrance}>
              <div className="estimate-summary">
                <strong className="estimate-number"><CountUp value={percentage} suffix="%" /></strong>
                <span className="outcome">{result.placement_status}</span>
              </div>
              <div className="probability-scale" aria-hidden="true">
                <motion.div className="meter-fill" initial={{ scaleX: reduced ? percentage / 100 : 0 }}
                  animate={{ scaleX: percentage / 100 }} transition={{ duration: reduced ? 0 : 0.58 }} />
              </div>
              <div className="scale-numbers" aria-hidden="true"><span>0%</span><span>50%</span><span>100%</span></div>
              {outside?.length
                ? <p className="range-note">Outside the training range for {outside.join(', ')}</p>
                : <p className="estimate-meta">{result.confidence} confidence <span>·</span> {modelName(result.model_type)}</p>}
            </motion.div>
          ) : (
            <motion.div key="empty" {...entrance}>
              <div className="estimate-summary"><strong className="estimate-number empty-number">—</strong></div>
              <div className="probability-scale" aria-hidden="true" />
              <div className="scale-numbers" aria-hidden="true"><span>0%</span><span>50%</span><span>100%</span></div>
              <p className="estimate-meta">Run a prediction to see the estimated probability</p>
            </motion.div>
          )}
        </AnimatePresence>
      </div>
    </section>
  );
}

function PredictionDesk() {
  const [result, setResult] = useState(null);
  const [history, setHistory] = useState([]);
  const [pending, setPending] = useState(false);
  const [error, setError] = useState('');
  const requestId = useRef(0);

  async function predict(event) {
    event.preventDefault();
    if (pending) return;
    const values = Object.fromEntries(Array.from(new FormData(event.currentTarget),
      ([key, value]) => [key, Number(value)]));
    setPending(true);
    setError('');
    try {
      const prediction = await requestJson('/predict', {
        method: 'POST', headers: { 'Content-Type': 'application/json' }, body: JSON.stringify(values),
      });
      const entry = { ...prediction, id: ++requestId.current, cgpa: values.CGPA };
      setResult(entry);
      setHistory(previous => [entry, ...previous.slice(0, 9)]);
      if (window.matchMedia('(max-width: 760px)').matches) {
        document.getElementById('estimate-heading').parentElement.scrollIntoView({ block: 'nearest' });
      }
    } catch (issue) {
      setError(issue.name === 'TimeoutError' ? 'Prediction timed out. Try again.' : issue.message);
    } finally {
      setPending(false);
    }
  }

  return (
    <section id="predict" tabIndex={-1} className="predict-section" aria-labelledby="predict-heading" data-intro>
      <div className="section-heading">
        <h2 id="predict-heading">Make a prediction</h2>
        <p>Enter the student’s academic and experience details</p>
      </div>
      <div className="prediction-layout">
        <form className="card profile-card" onSubmit={predict} aria-busy={pending}>
          <div className="panel-kicker"><ClipboardList /><h3>Student profile</h3></div>
          <div className="form-grid">
            {fields.map(({ name, label, maximum, step, example, unit }) => (
              <div className="field" key={name}>
                <label htmlFor={name}>{label}</label>
                <span className="input-box">
                  <input id={name} name={name} type="number" required min={0} max={maximum} step={step} defaultValue={example}
                    aria-describedby={unit ? name + '-unit' : undefined} />
                  {unit && <span className="input-unit" id={name + '-unit'}>{unit}</span>}
                </span>
              </div>
            ))}
          </div>
          <div className="form-actions">
            <motion.button className="button primary" type="submit" disabled={pending} whileTap={{ scale: 0.98 }}>
              {pending ? 'Running prediction…' : 'Run prediction'}<ArrowRight />
            </motion.button>
            <AnimatePresence initial={false}>
              {error && <motion.p key="error" className="error-message" role="alert" {...entrance}>{error}</motion.p>}
            </AnimatePresence>
          </div>
        </form>
        <div className="prediction-aside">
          <PredictionResult result={result} />
          <section className="card history" aria-labelledby="history-heading">
            <div className="panel-kicker"><History /><h3 id="history-heading">Recent predictions</h3></div>
            {history.length === 0 && <p className="history-empty">Your predictions for this session will appear here</p>}
            <ul className="history-list" aria-label="Session predictions" data-lenis-prevent>
              <AnimatePresence initial={false}>
                {history.map(entry => (
                  <motion.li key={entry.id} {...entrance} layout="position">
                    <span>CGPA {entry.cgpa.toFixed(1)}</span>
                    <span className="history-status">{entry.placement_status}</span>
                    <strong>{Math.round(entry.probability_placed * 100)}%</strong>
                  </motion.li>
                ))}
              </AnimatePresence>
            </ul>
          </section>
        </div>
      </div>
    </section>
  );
}

export default function Dashboard() {
  const dashboard = useRef(null);
  const reduced = useReducedMotion();
  const { status, info } = useModel();

  useEffect(() => {
    document.getElementById(window.location.hash.slice(1))?.scrollIntoView();
  }, []);

  useLayoutEffect(() => {
    if (reduced) return;
    const root = dashboard.current;
    const context = gsap.context(() => {
      gsap.from('[data-intro]', {
        y: 14, opacity: 0, duration: 0.62, stagger: 0.06, ease: 'power3.out', clearProps: 'transform,opacity',
      });
    }, dashboard);
    const lenis = new Lenis({ lerp: 0.13 });
    const frame = seconds => lenis.raf(seconds * 1000);
    function followAnchor(event) {
      if (event.defaultPrevented || event.button !== 0 || event.metaKey || event.ctrlKey || event.shiftKey || event.altKey) return;
      const link = event.target.closest('a[href^="#"]');
      const target = link && document.getElementById(link.hash.slice(1));
      if (!target) return;
      event.preventDefault();
      if (window.location.hash !== link.hash) window.history.pushState(null, '', link.hash);
      target.focus({ preventScroll: true });
      lenis.scrollTo(target, { offset: target === root ? 0 : -104 });
    }
    root.addEventListener('click', followAnchor);
    lenis.on('scroll', ScrollTrigger.update);
    gsap.ticker.add(frame);
    return () => {
      root.removeEventListener('click', followAnchor);
      gsap.ticker.remove(frame);
      lenis.destroy();
      context.revert();
    };
  }, [reduced]);

  return (
    <div id="top" tabIndex={-1} ref={dashboard}>
      <a className="skip-link" href="#predict">Skip to prediction</a>
      <header className="site-header">
        <div className="frame header-content">
          <a className="brand" href="#top"><span className="brand-icon"><GraduationCap /></span>Placement Prediction</a>
          <nav aria-label="Dashboard sections">
            <a href="#predict">Predict</a><a href="#experiments">Experiments</a><a href="#resources">Resources</a>
          </nav>
          <span className={'service-status ' + status} role="status"><i aria-hidden="true" />{statusText[status]}</span>
        </div>
      </header>
      <main className="frame">
        <section className="hero" aria-labelledby="page-title">
          <div className="hero-copy">
            <div className="eyebrow" data-intro><span /> MLOps lab</div>
            <h1 id="page-title" data-intro>Student placement<br className="desktop-break" /> prediction</h1>
            <p data-intro>Estimate a student’s placement probability and see how the model was evaluated.</p>
            <div className="hero-actions" data-intro>
              <a className="button primary" href="#predict">Start a prediction<ArrowDown /></a>
              <a className="text-link" href="/docs">API docs<ArrowUpRight /></a>
            </div>
          </div>
          <TrainingChart info={info} />
        </section>
        <section className="pipeline" aria-labelledby="pipeline-title" data-intro>
          <div className="pipeline-heading"><h2 id="pipeline-title">Deployment pipeline</h2>
            <a className="text-link" href={repository + '/actions'}>GitHub Actions<ArrowUpRight /></a>
          </div>
          <ol>
            {pipeline.map(([label, Icon]) => <li key={label}><span><Icon />{label}</span></li>)}
          </ol>
        </section>
        <Metrics info={info} />
        <PredictionDesk />
        <section id="experiments" tabIndex={-1} className="lower-section" aria-labelledby="experiments-heading">
          <AnimatedContent>
            <div className="section-heading">
              <h2 id="experiments-heading">Experiments</h2>
              <p>How the project is trained, tracked, and served</p>
            </div>
            <div className="experiment-table" tabIndex={0} data-lenis-prevent aria-label="Experiment details">
              <table>
                <thead><tr><th scope="col">Experiment</th><th scope="col">Project file</th><th scope="col">Role</th><th scope="col">Area</th></tr></thead>
                <tbody>
                  {experiments.map(([name, file, role, area]) => (
                    <tr key={name}>
                      <th scope="row">{name}</th><td><code>{file}</code></td><td>{role}</td><td>{area}</td>
                    </tr>
                  ))}
                </tbody>
              </table>
            </div>
          </AnimatedContent>
        </section>
        <section id="resources" tabIndex={-1} className="lower-section resources-section" aria-labelledby="resources-heading">
          <AnimatedContent>
            <div className="section-heading"><h2 id="resources-heading">Resources</h2></div>
            <ul className="resources">
              {resources.map(([title, description, href]) => (
                <li key={title}><a href={href}>
                  <span><strong>{title}</strong><small>{description}</small></span>
                  {href.startsWith('/') ? <ArrowRight /> : <ArrowUpRight />}
                </a></li>
              ))}
            </ul>
          </AnimatedContent>
        </section>
      </main>
      <footer className="site-footer">
        <div className="frame footer-content">
          <span><GraduationCap /> Student Placement Prediction</span>
          <a className="text-link" href={repository}><FileCode2 /> Source code <ArrowUpRight /></a>
        </div>
      </footer>
    </div>
  );
}
