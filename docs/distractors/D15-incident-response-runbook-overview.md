# Incident response runbook overview (POL-D15)

## Purpose and scope
Northwind is committed to maintaining high availability and security across all software systems. This document outlines the standard operational procedure for identifying, containing, and resolving technical incidents. All engineering and operations personnel must adhere to these guidelines to ensure rapid service restoration and minimal customer impact.

## Incident severity levels
To prioritize response efforts effectively, incidents are categorized into three distinct severity levels:
* **Severity 1 (Critical):** Complete system outage, critical data loss, or severe security breach affecting a majority of active users.
* **Severity 2 (Major):** Partial service degradation, intermittent failures, or loss of secondary features impacting a significant subset of users.
* **Severity 3 (Minor):** Minor bugs, cosmetic issues, or backend warnings that do not directly disrupt core user workflows.

## Response phases
Every incident lifecycle progresses through four standardized phases:
* **Detection and triage:** Automated monitoring systems trigger alerts, or users submit reports. The on-call engineer assesses the alert, verifies the underlying issue, and assigns the correct severity level.
* **Containment:** The response team implements immediate mitigation steps to stop the spread of the issue, isolate affected components, and protect sensitive data.
* **Resolution and recovery:** Engineers apply permanent fixes, restore corrupted databases, and verify system stability through comprehensive testing.
* **Post-incident review:** The team conducts a blameless retrospective within forty-eight hours to document root causes and identify preventative engineering tasks.

## Communication protocols
Clear communication is vital during active incidents. Engineers must update the internal status channel every thirty minutes during Severity 1 events. The designated communications lead will post updates to the public status dashboard and notify customer support representatives when functionality changes occur.

## Roles and responsibilities
* **Incident commander:** Coordinates the response effort, delegates technical tasks, and manages communication flow.
* **Communications lead:** Drafts status updates for internal stakeholders and external channels.
* **Technical responders:** Execute diagnostic procedures, write code patches, and deploy fixes to production environments.
