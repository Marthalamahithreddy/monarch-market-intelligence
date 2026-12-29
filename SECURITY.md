# Security

## Report a problem privately

Please do not open a public issue. On GitHub, open the [Security page](https://github.com/Marthalamahithreddy/monarch-market-intelligence/security) of this project and press **Report a vulnerability**. Only you and the project can read it.

Say what someone could do with the problem, how to repeat it, and which version of MMI and which system you use. Leave out your own trades, keys and email address. One person looks after MMI in their free time, so an answer can take a few days.

Fixes go into the newest version only. In MMI, press **Update** to get it.

## What matters most

- Another website, program or person on the network reading or changing what is in MMI.
- A file, filing, headline or company name that makes MMI run something or show something false.
- An update or install that puts something other than MMI on a computer.
- Keys, trades or an email address ending up in a log, a message or a request where they do not belong.

## How MMI protects you

- It answers only to your own computer, and refuses changes that another website asks for.
- It has no account and no server of its own. Trades and notes are files on your computer, and keys are in a file named `.env` that git ignores.
- An update must match the fingerprint that GitHub gives for it. MMI backs up your data and tries the new version on a copy first.

Whoever can sign in to your computer as you can also open MMI. It is not signed with a paid certificate, so download it only from [this project's page](https://github.com/Marthalamahithreddy/monarch-market-intelligence/releases/latest).
