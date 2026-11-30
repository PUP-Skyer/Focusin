import {
  BackendError,
  createDatabaseClient,
  createSiteContext,
  errorResponse,
  requireUser,
} from './_qoder/backend.mjs'
import { application } from './routes.mjs'

const handle = application({
  db: createDatabaseClient(),
  requireUser,
  BackendError,
  config: {
    tokenKey: Deno.env.get('FOCUSIN_TOKEN_KEY') || '',
  },
})

Deno.serve(async request => {
  let context
  try {
    context = createSiteContext(request)
    return await handle(context)
  } catch (error) {
    return errorResponse(error, context?.requestId)
  }
})
