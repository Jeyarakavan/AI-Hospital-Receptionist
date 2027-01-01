# Hospital workflows

## Outpatient

1. **Arrive.** Reception searches the NIC. Found: open the record. Not found: register once. The patient gets a queue number, with or without an appointment.
2. **Triage.** A nurse records vital signs and chooses red, yellow or green. Dangerous readings with a lower priority stop the nurse, until they choose red or write the reason.
3. **Doctor.** Red first, then yellow, then by arrival. The visit cannot be finished without a note and a diagnosis.
4. **Tests.** Ordered, sample taken, result entered, checked, released. Dangerous values alert the doctor. Patients see released results only.
5. **Medicines.** Prescribing checks allergies and repeated medicines. The pharmacy gives out the batch that expires first, and never an expired one.
6. **Home.** Advice and a follow-up date go into the patient's record.

## Ward

1. The doctor asks for a bed. The nurse chooses one. A bed holds one patient, and a male or female ward warns about a mismatch.
2. At each medicine round, the nurse types the NIC or hospital number **from the wristband**. A wrong number is refused, and so is a dose given too early without a reason.
3. The doctor signs the discharge summary. Then the ward discharges the patient, and the bed goes to cleaning.
4. Missing results or medicines give a warning. An unpaid bill never keeps a patient in hospital.

## Emergency

An unknown person can be registered with a short description and treated at once. The NIC and name are added later.

## Identity

| Who | What is recorded |
|---|---|
| Aged 16 or over | NIC, old or new format |
| Child | Name and NIC of a parent or guardian |
| Visitor from abroad | Passport |
| Card lost or never issued | The reason |
| Unconscious or unknown | A short description |

The hospital can only check that a NIC number is possible. Nobody publishes a way to check that it exists, so staff must look at the card.

## Sources

- [National Digital Health Guidelines and Standards, Sri Lanka, version 2](https://www.health.gov.lk/wp-content/uploads/2023/11/NDHGS-v2.pdf): the format of the Personal Health Number. Its first four characters must be issued by the Ministry of Health. `WH22` is only an example.
- [Department for Registration of Persons](https://drp.gov.lk/en/faq.php): changing an old NIC number into a new one. The birth date rule is widely described, but we found no official page for it, so it only gives warnings to staff.
- [NEWS2, Royal College of Physicians](https://www.rcp.ac.uk/improving-care/resources/national-early-warning-score-news-2/): for people aged 16 or over who are not pregnant.
- [WHO triage tools](https://www.who.int/tools/triage): three urgency levels and high-risk vital signs.
- [HL7 FHIR R4](https://hl7.org/fhir/R4/valueset-appointmentstatus.html): names for appointment states.
- [1990 Suwa Seriya](https://www.1990.lk/): the free ambulance service.
- [Care](https://github.com/ohcnetwork/care) and [Bahmni](https://www.bahmni.org/): open hospital systems we compared with.
- [NHS digital service manual](https://service-manual.nhs.uk/accessibility): accessible health websites.
