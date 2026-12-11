<!-- coderabbit-ai-generated:v1 -->

<!-- coderabbit-ai-generated:v1 -->

<!-- coderabbit-ai-generated-section:v1:bdb8507e68c10f76cb17136cf56fe6db40a7fdd836cfbd48a02718d8e3a65a9c -->

# Research questions and source trails

These examples show how to move from a historical question to a source and then check a modern explanation. The screenshots and the eclipse search are from 11 December 2026; collection results can change.

<!-- /coderabbit-ai-generated:v1 -->

```mermaid
flowchart LR
    LQ["Leonardo: why does the sky look blue?"] --> LS["Search: sky looks blue"]
    LS --> LR["Matched excerpt: Leonardo's notebooks"]
    LR --> LA["Modern explanation: atmospheric scattering"]
    NQ["Newton: how does matter bend light?"] --> NS["Search: Opticks Newton"]
    NS --> NR["Catalog lead: a 1704 edition"]
    NR --> NA["Modern explanation: refraction"]
```

## Leonardo and the blue sky

**Question.** Why does the sky look blue? In [his notebooks, chapter VI, section 302](https://en.wikisource.org/wiki/The_Notebooks_of_Leonardo_Da_Vinci/VI), Leonardo discussed the color of the sky and offered an explanation. This is his historical account, not a formal question quoted from his notebook.

**Search → result.** Choose **Exact passage**, enter `sky looks blue`, select **Wikisource**, and clear both year fields. The search returned [The Notebooks of Leonardo Da Vinci/VI](https://en.wikisource.org/?curid=49534) with an excerpt containing those words. The provider did not supply a year for this result, so a year filter would exclude it.

![The app shows an exact match in Leonardo's notebooks and highlights the words sky looks blue.](media/leonardo-search.png)

**Modern explanation.** Air molecules scatter shorter wavelengths of sunlight more strongly; scattered blue light reaches us from many directions. [NASA explains the process.](https://spaceplace.nasa.gov/blue-sky/en/)

**Why this is useful.** The match leads to Leonardo's own account, where a reader can compare his explanation with current evidence. The match alone does not establish that his explanation is correct.

## Newton and bending light

**Question.** In [Query 1 at the end of *Opticks*](https://www.newtonproject.ox.ac.uk/view/texts/normalized/NATP00051), Newton asked whether bodies act on light and bend its rays, and about the strength of that action at different distances.

**Search → result.** Choose **Collection search**, enter `Opticks Newton`, select **Internet Archive** and **Open Library**, and set **To year** to `1899`. One result was [1704 Newton Opticks 1. ed.](https://archive.org/details/1704-newton-opticks-1ed). It is a catalog lead: open it to examine the edition. The separately linked Newton Project transcription above is from the 1718 edition.

![The app shows a catalog result for Newton's Opticks from 1704.](media/newton-search.png)

**Modern explanation.** A ray can change direction as light enters another medium because its speed changes; the indices of refraction and Snell's law predict the angle. [OpenStax explains refraction.](https://openstax.org/books/college-physics-2e/pages/25-3-the-law-of-refraction) This addresses refraction, not every part of Newton's proposed account of action at a distance.

<!-- coderabbit-ai-generated:v1 -->

<!-- coderabbit-ai-generated-section:v1:ad973e2696a526da5038459cf6130c2e68bd26c59a8289e37b2296911f2bcb47 -->

**Why this is useful.** The search locates editions to examine; the transcription identifies Newton's actual question; a modern source helps evaluate one part of it. A catalog title by itself does not confirm that the question appears in a particular scan.

## A 2026 eclipse and a historical test of relativity

**Question.** What does the total solar eclipse on 12 August 2026 have in common with the 1919 eclipse used to test Einstein's prediction?

**Search → historical lead.** In **Collection search**, enter `1919 solar eclipse Einstein`, select **Internet Archive**, and set **From year** to `1919` and **To year** to `1930`. The search on 11 December 2026 returned two Archive records, including [The Solar Eclipse of May 29, 1919, and the Einstein Effect](https://archive.org/details/jstor-6866), published by *The Scientific Monthly* in 1920. This is a catalog lead, not an assertion that every matching record answers the question. The default **To year** of 1899 would exclude this report.

<!-- coderabbit-ai-generated:v1 -->

<!-- coderabbit-ai-generated-section:v1:071e8b186f21463ccf9488846acdb0dbf5e56641edc7490cede9bfb3b36856c7 -->

**Lead → passage.** To check the searchable text, choose **Exact passage**, enter `the displacements of`, add the title hint `The Solar Eclipse of May 29 1919 and the Einstein Effect`, and keep Internet Archive and the 1919–1930 year range selected. The app found the 1920 report and read public OCR for two candidate records. The report describes stellar displacement and the results from Sobral and Príncipe. Its [OCR](https://archive.org/download/jstor-6866/6866_djvu.txt) can contain transcription errors, so check the scan before relying on precise wording or figures. The [original 1920 observation paper by Dyson, Eddington and Davidson](https://doi.org/10.1098/rsta.1920.0009) is a separate primary source; identifying it confirms the paper's existence and authorship, not the accuracy of every claim in the 1920 summary.

![The app highlights a passage in the 1920 eclipse report and shows the selected year range.](media/eclipse-search.png)

<!-- /coderabbit-ai-generated:v1 -->

**Answer.** Both were total solar eclipses. In 1919, observers photographed stars near the darkened Sun and used their apparent positions to test the predicted deflection of light by the Sun's gravitational field. [NASA's eclipse table](https://eclipse.gsfc.nasa.gov/SEdecade/SEdecade2021.html) lists the 2026 event as a total eclipse. These sources do not establish that the 1919 experiment was repeated in 2026.

<!-- coderabbit-ai-generated:v1 -->

<!-- coderabbit-ai-generated-section:v1:070cc438486306bd756809664299f8eea2655e03ba07e55b45ef303c26d1e5a0 -->

**What the test showed.** This search connected a current event to a contemporary historical account and a source to investigate further. A longer search, `testing the general theory of relativity`, returned no Archive or Open Library leads in the same year range. Library of Congress was unavailable during the first search. Shorter terms and an explicit title hint helped locate and check the report, but one successful example does not establish comprehensive coverage or a new scientific discovery. Results and provider availability can change. A record's year is its catalog date, which can differ from the date of an event it describes; the app excludes undated records when a year filter is active.

## A 2026 health-service question

**Question.** What eye-related concerns were reported after the August 2026 eclipse?

<!-- coderabbit-ai-generated:v1 -->

<!-- coderabbit-ai-generated-section:v1:edcecdd08dcbf39c01cc790c6c5c67945d6119219df8f0c4f0307e644e8cc282 -->

<!-- coderabbit-ai-generated-section:v1:b7dea08b929f5120924365fbdd5dcf80a4838a21f10cfc9e7002c6d157618e0a -->

**Search → current study.** In **Collection search**, enter `total solar eclipse`, select **Europe PMC**, and set both year fields to `2026`. On 11 December 2026, one of the first 50 results was a [2026 study of eclipse-related emergency ophthalmology presentations](https://pmc.ncbi.nlm.nih.gov/articles/PMC13709600/). Open the study itself for its methods and findings; the result is a catalog lead.

<!-- /coderabbit-ai-generated:v1 -->

**What the study reported.** At one Birmingham eye casualty unit, ten of 128 attendances on 13 August 2026 were related to the eclipse. The authors did not identify characteristic acute solar retinopathy among those ten patients. This was an observational case series covering one unit and one day; it cannot establish outcomes across the UK or rule out later presentations. The search shows how the app can connect a current question to a study for examination, not prove the answer from the catalog result alone.


<!-- /coderabbit-ai-generated:v1 -->


<!-- /coderabbit-ai-generated:v1 -->
