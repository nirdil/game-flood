// Starts this repository's workflow on time, from Cloudflare's clock.
//
// GitHub's own schedule can start a run hours late, or not at all. This Worker asks GitHub to start it instead:
// the count once a day at 09:17 UTC, and the lists of games every half hour. The times are in wrangler.jsonc.
//
// It needs one secret, GITHUB_TOKEN: a fine-grained token for this repository only, with "Actions: read and write".
// The token is kept by Cloudflare as a secret of the Worker. It is never written in a file.

const REPO = 'nirdil/game-flood';
const WORKFLOW = 'count.yml';

function whatToStart(time) {                            // the workflow's input "what": the count at 09:17 UTC, the lists at any other time
  const t = new Date(time);
  return t.getUTCHours() === 9 && t.getUTCMinutes() === 17 ? 'count' : 'games';
}

async function start(what, env) {
  if (!env.GITHUB_TOKEN) throw new Error('The secret GITHUB_TOKEN is not set.');
  const answer = await fetch(`https://api.github.com/repos/${REPO}/actions/workflows/${WORKFLOW}/dispatches`, {
    method: 'POST',
    headers: {
      'Authorization': `Bearer ${env.GITHUB_TOKEN}`,
      'Accept': 'application/vnd.github+json',
      'Content-Type': 'application/json',
      'User-Agent': 'new-games-counter-trigger',
    },
    body: JSON.stringify({ ref: 'main', inputs: { what } }),
  });
  // An error here shows in the Worker's logs, with the time it happened. (401: the token is wrong or has run out.)
  if (!answer.ok) throw new Error(`GitHub answered ${answer.status} when asked to start "${what}".`);
  console.log(`Started "${what}".`);
}

export default {
  async scheduled(controller, env) {
    await start(whatToStart(controller.scheduledTime), env);
  },
  fetch() {                                             // the Worker has nothing to show to a visitor
    return new Response('Not found', { status: 404 });
  },
};
