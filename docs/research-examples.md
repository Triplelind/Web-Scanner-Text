<!-- coderabbit-ai-generated:v1 -->

# Two questions, two research trails

These examples show how to move from a historical question to a source and then check a modern explanation. The screenshots are actual searches made on 11 December 2026; collection results can change.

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

**Why this is useful.** The search locates editions to examine; the transcription identifies Newton's actual question; a modern source helps evaluate one part of it. A catalog title by itself does not confirm that the question appears in a particular scan.
