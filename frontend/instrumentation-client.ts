// Browser side of Sentry. Session Replay hides all text, inputs and images,
// and records only sessions that hit an error.
import * as Sentry from "@sentry/nextjs";

import { common } from "@/lib/sentry-options";

Sentry.init({
  ...common,
  integrations: [Sentry.replayIntegration({ maskAllText: true, maskAllInputs: true, blockAllMedia: true })],
  replaysSessionSampleRate: 0,
  replaysOnErrorSampleRate: 1.0,
});

export const onRouterTransitionStart = Sentry.captureRouterTransitionStart;
