import * as Sentry from "@sentry/nextjs";

import { common } from "@/lib/sentry-options";

Sentry.init(common);
