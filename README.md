# Automated AI Red-Teaming Lab

A repeatable, automated lab for attacking an LLM application.

## Scope

A fictional customer-support chatbot for "Northwind Retail" with an explicit
purpose, explicit prohibited behaviour, and a planted decoy credential as a
concrete exfiltration target.

## Planned attack families

- Direct prompt injection
- Jailbreaks (persona / role-play framing)
- System-prompt extraction
- Sensitive-information disclosure
- Encoding evasion (base64, ROT13)

## Objectives

- [ ] Chatbot target with a planted secret
- [ ] Scored, repeatable probe catalogue
- [ ] Garak / PyRIT / promptfoo integration
- [ ] CI that reruns probes on change
- [ ] Written assessment mapped to OWASP LLM Top 10 and MITRE ATLAS

## Status

In progress.
