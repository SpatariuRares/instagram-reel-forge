# Activate branch CI after publication (#65)

**Prepared, not activated.** #62 follows the approved sequencing in Spec #9:
keep PR/manual-only CI while private; activate push coverage under #65 only after
#64 confirms public visibility. The pending [patch](enable-push-ci.patch) targets
`.github/workflows/ci.yml` from baseline `ae42142`. It changes triggers/comments
only; jobs, steps, permissions, timeout, and concurrency behavior stay unchanged.

## Expected trigger matrix after activation

| Event | Eligible for CI? |
| --- | --- |
| Push to `develop` or `main` | Yes |
| Push to `feature/example`, `develop-extra`, or any other branch | No push-triggered run |
| Tag push (including a tag named `main`) | No |
| PR opened, reopened, or head updated, including fork PRs | Yes, subject to GitHub approval/conflict policies |
| Manual dispatch | Yes, subject to GitHub access/default-branch requirements |

The branch filter does not restrict PRs. A feature push updating an open PR may
still produce a **pull_request** run; that is not a push-triggered run.

## Permission review before public visibility

Source verified in the sole checked-in workflow at `ae42142`:

- It uses `pull_request`, not `pull_request_target`, and `ubuntu-latest` rather
  than a self-hosted runner. It runs PR-controlled code/dependency installation.
- No workflow/job `permissions`, explicit secrets references, custom token,
  environment, deploy/publish step, or reusable-workflow secret forwarding exists.
- `actions/checkout@v4` has no input overrides. Its upstream v4 inputs default to
  `github.token` and `persist-credentials: true`; subsequent code can therefore
  access the checkout credential. No explicit credential opt-out is checked in.
- `astral-sh/setup-uv@v6`, locked dependency sync, Ruff lint/format checks, and
  unittest discovery remain unchanged. Action refs are major tags, not SHA pins.

**Not verified:** repository/organization/enterprise Actions defaults, effective
runtime token scopes, fork approval rules, private-fork secret/write-token options,
allowed-action policy, configured secrets/environments, and live run behavior.
These settings are not represented by the checked-in workflow; no authenticated
settings inspection was authorized. Absence of secret references does not prove
that executable PR code cannot access credentials.

GitHub normally withholds secrets and makes fork-PR tokens read-only, but policy
exceptions exist. The owner must check effective settings **before #64**, record
sanitized evidence in the private preflight (#63), and resolve unsafe exceptions:

- [ ] Confirm least-privilege default workflow token permissions and inspect an
      authorized run's effective permissions; CI does not require repository writes.
- [ ] Confirm fork runs cannot receive write tokens or secrets; review private-fork
      settings before publication and the intended public fork approval policy.
- [ ] Confirm untrusted contributors require the intended approval, allowed actions
      are approved, and no environment grants credentials to this job.
- [ ] Decide whether to separately harden CI with explicit `contents: read` and
      checkout `persist-credentials: false` before publication. Neither protection
      is present in this trigger-only patch; record the decision and any follow-up.

This review is a source assessment, not a settings sign-off or a claim of safe
runtime permissions. Unresolved permission/credential exposure blocks publication.

## Owner handoff for #65

After public visibility is verified and activation is authorized, from the
repository root on the approved candidate:

```sh
git apply --check docs/release/enable-push-ci.patch
git apply docs/release/enable-push-ci.patch
git diff --check
git diff -- .github/workflows/ci.yml
```

If the patch no longer applies, rebase/review its intent against the current
workflow; do not force it. Use the authorized contribution/merge workflow to get
the change onto **both** branches without bypassing branch protection. A patch
remaining only on a feature branch enables neither target branch.

Record successful eligible **push** runs on `develop` and `main` (event, branch,
commit, run URL, result), plus retained PR and manual runs. Verify an authorized
non-target branch push has no push-triggered run; distinguish any PR run. If an
eligible run is missing, inspect event eligibility and repository policy rather
than claiming success. No push, workflow execution, settings change, or live-run
verification occurred during #62; all live checks remain pending under #65.

## Evidence and references

Local preparation verified the baseline lacks push coverage, patch application
in external scratch, the trigger matrix, unchanged jobs/concurrency, and an
untouched active workflow. These are static checks, not Actions execution.

- [GitHub trigger/filter syntax](https://docs.github.com/en/actions/reference/workflows-and-actions/workflow-syntax#onpushbranchestagsbranches-ignoretags-ignore)
- [Fork PR behavior and policies](https://docs.github.com/en/actions/reference/workflows-and-actions/events-that-trigger-workflows#pull_request)
- [Token permission calculation and fork exceptions](https://docs.github.com/en/actions/reference/workflows-and-actions/workflow-syntax#permissions)
- [Checkout v4 credential defaults](https://raw.githubusercontent.com/actions/checkout/v4/action.yml)
