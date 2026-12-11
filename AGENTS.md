# AGENTS.md

This repository is a public marketplace. Every contribution must be reusable,
customer-neutral, and safe to index publicly.

## Public information boundary

- Never put a tenant, customer, prospect, partner, or other confidential identity
  in tracked files, paths, filenames, Agent, Team or Skill IDs, frontmatter, descriptions,
  examples, fixtures, memories, generated artifacts, or screenshots.
- Apply the same rule to Git metadata and collaboration text: branch names, commit
  subjects and bodies, PR or issue titles and bodies, comments, and review replies.
- Describe reusable capabilities with domain-neutral roles and entities. Put
  customer-specific prompts, facts, mappings, examples, data, and deployment
  settings only in private AgentFS homes, private repositories, or private runtime
  configuration.
- Do not add a real confidential token to a denylist, test fixture, documentation,
  or example. A literal denylist in a public repository creates a second leak.

## External dependency disclosure

- A Skill, Agent or Team that relies on separately licensed, purchased, hosted, or
  deployed third-party software must disclose that dependency in its discovery
  description, `compatibility` field, localized marketplace text, and execution
  instructions.
- Distinguish an included connector or adapter Tool from the external product it
  accesses. Never imply that registering a Tool bundles, licenses, installs, pays
  for, or operates the third-party product.
- State the operator prerequisites, applicable licensing or usage terms, separate
  costs when relevant, connection readiness checks, and safe degraded behavior.
  If the dependency is unavailable, stop before the external call and never
  fabricate a successful result.

## Required pre-publication check

Before committing or opening/updating a PR:

1. Check the working tree for disclosures covered by the public information boundary,
   including hidden files except `.git`.
2. Review new paths, branch names, commit messages, and proposed PR, issue, and
   review text under the same boundary.
3. Review examples in context. Remove customer-specific organization shapes,
   operating details, and private facts even when names have been generalized.
4. Run the repository validation and translation-freshness checks documented in
   `README.md`.

Resolve any disclosures before publication. Record only the outcome in public
review notes.

## Incident response

If confidential identity or data reaches the public repository:

1. Stop the merge or release and neutralize all editable GitHub metadata.
2. Replace the public content with a genuinely reusable abstraction; do not merely
   rename the customer.
3. If reachable Git history is affected, make a mirror backup, rewrite only the
   affected history, verify expected tree objects, push with an exact lease, and
   restore branch protections immediately.
4. Treat pull-request refs, cached views, reviews, notifications, and search-engine
   caches as separate surfaces. Follow the hosting provider's sensitive-data
   removal process instead of claiming that a force-push removed them.
5. Re-run all publication checks before reopening or merging work.

## Pull Request format

Every PR (manual, agent-authored, or automated) should use the five sections defined
in `.github/pull_request_template.md`:

1. `## 改了什么 / What Changed` — concise summary of intent and modified files.
2. `## 修改前 / Before` — prior behavior, wording, pin, or issue being fixed.
3. `## 修改后 / After` — new behavior, wording, pin, or outcome.
4. `## 影响了什么 / Impact` — affected scope and explicit unchanged boundaries.
5. `## 怎么验证 / Verification` — commands/checks actually run and any unexecuted boundaries.

## Instruction synchronization

`AGENTS.md` and `CLAUDE.md` are equivalent repository policy entrypoints. Any
substantive change to one must be made to the other in the same commit.
