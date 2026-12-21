# Legacy neural validation fixtures

These are the **unchanged upstream test files** for the separate neural
implementation. They are not collected by the primary rule-engine test suite.

They test the original neural frontend and a rule-prior-based transformer,
including its older shared normalization and rule decisions. With the newer
primary engine, 14 out of 25 of these runs disagreed before this explicit
separation. That is evidence that the frontends are different—not a licence to
change the rule engine, owner Gold, or neural weights merely to satisfy old
fixtures.

The original full frontend and these same tests are preserved on the
`neural-experimental` branch. Validate them against that implementation before
making neural-training or production claims. The primary engine instead runs
small explicit API/model-loading checks; those do not constitute an unseen-word
accuracy evaluation.
