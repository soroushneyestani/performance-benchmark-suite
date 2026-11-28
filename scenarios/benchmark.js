import { check } from 'k6';
import crypto from 'k6/crypto';
import exec from 'k6/execution';
import http from 'k6/http';
import { Counter, Rate, Trend } from 'k6/metrics';

const config = JSON.parse(__ENV.BENCH_CONFIG);
const port = /^http:\/\/127\.0\.0\.1:([1-9][0-9]{0,4})$/.exec(__ENV.BENCH_TARGET);
if (!port || Number(port[1]) > 65535 || !/^[0-9a-f]{32,128}$/.test(__ENV.BENCH_TOKEN)) {
  throw new Error('Use the benchmark launcher to start or verify an owned loopback target');
}

const isWork = config.path === '/work';
if (!((isWork && config.method === 'POST') || (config.path === '/failure' && config.method === 'GET'))) {
  throw new Error('Only the synthetic work and controlled failure routes are supported');
}

const requestUrl = __ENV.BENCH_TARGET + config.path;
const payload = isWork ? JSON.stringify({ seed: config.seed, fixture: config.fixture }) : null;
let digest = `${config.seed}:${config.fixture}`;
if (isWork) {
  for (let round = 0; round < 16; round += 1) {
    digest = crypto.sha256(digest, 'hex');
  }
}

const latency = new Trend('bench_latency', true);
const successLatency = new Trend('bench_success_latency', true);
const failureLatency = new Trend('bench_failure_latency', true);
const requests = new Counter('bench_requests');
const errors = new Rate('bench_errors');

const runOptions = {
  timeUnit: '1s',
  preAllocatedVUs: config.vus,
  maxVUs: config.vus,
  gracefulStop: `${config.timeout_ms}ms`,
};

function steady(rate, duration) {
  return { ...runOptions, executor: 'constant-arrival-rate', rate, duration: `${duration}s` };
}

const stress = config.scenario === 'stress';
const measurement = stress
  ? {
      ...runOptions,
      executor: 'ramping-arrival-rate',
      startRate: config.rate,
      stages: config.stages.map((stage) => ({ duration: `${stage.duration_seconds}s`, target: stage.rate })),
    }
  : steady(config.rate, config.duration_seconds);
const scenarios = { measurement: { ...measurement, tags: { phase: 'measurement' } } };
if (config.warmup_seconds > 0) {
  scenarios.warmup = { ...steady(config.rate, config.warmup_seconds), tags: { phase: 'warmup' } };
  scenarios.measurement.startTime = `${config.warmup_seconds * 1000 + config.timeout_ms}ms`;
}

export const options = {
  scenarios,
  maxRedirects: 0,
  discardResponseBodies: false,
  tags: Object.fromEntries(Object.entries(config.tags).map(([key, value]) => [`label_${key}`, value])),
  summaryTrendStats: ['avg', 'min', 'max', 'p(50)', 'p(95)', 'p(99)', 'count'],
  thresholds: {
    bench_requests: ['count>0'],
    bench_errors: [`rate<=${config.thresholds.max_error_rate}`],
    bench_latency: [`p(95)<=${config.thresholds.max_p95_ms}`, `p(99)<=${config.thresholds.max_p99_ms}`],
  },
};

const responseCallback = http.expectedStatuses(config.expected_status);
const requestParams = {
  headers: { 'Content-Type': 'application/json', 'X-Benchmark-Token': __ENV.BENCH_TOKEN },
  redirects: 0,
  timeout: `${config.timeout_ms}ms`,
  responseCallback,
  tags: { name: config.path },
};

function bucketIndex(elapsedMs) {
  if (!stress) {
    return Math.min(Math.floor(elapsedMs / 5000), Math.ceil(config.duration_seconds / 5) - 1);
  }
  let endMs = 0;
  for (let index = 0; index < config.stages.length; index += 1) {
    endMs += config.stages[index].duration_seconds * 1000;
    if (elapsedMs < endMs) return index;
  }
  return config.stages.length - 1;
}

function matchesBody(response) {
  try {
    const body = response.json();
    if (!body) return false;
    if (!isWork) return body.error === 'controlled_failure';
    return body.seed === config.seed && body.fixture === config.fixture && body.digest === digest;
  } catch (_) {
    return false;
  }
}

export default function () {
  const elapsedMs = Math.max(0, Date.now() - exec.scenario.startTime);
  const response = http.request(config.method, requestUrl, payload, requestParams);
  const passed = check(response, {
    'expected status': (value) => value.status === config.expected_status,
    'expected synthetic response': matchesBody,
  });
  if (exec.scenario.name !== 'measurement') return;

  const tags = { bucket: String(bucketIndex(elapsedMs)) };
  const duration = response.timings.duration;
  requests.add(1, tags);
  errors.add(!passed, tags);
  latency.add(duration, tags);
  if (passed) {
    successLatency.add(duration, tags);
  } else {
    failureLatency.add(duration, tags);
  }
}

export function handleSummary(data) {
  return { 'summary.json': JSON.stringify(data, null, 2) + '\n' };
}
