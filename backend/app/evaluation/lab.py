"""Searchable copies of the benchmark lectures, built in memory for any configuration."""

from collections.abc import Sequence
from functools import cached_property

from app.chunking.chunkers import ChunkConfig, chunk_document
from app.embeddings.base import windows
from app.embeddings.sentence_transformer import SentenceTransformerEmbedder, get_embedder
from app.evaluation.dataset import Benchmark, Question, Split
from app.evaluation.metrics import Moment
from app.preprocessing.document import TranscriptDocument
from app.retrieval.engine import retrieve
from app.retrieval.faiss_index import VectorIndex
from app.retrieval.reranker import Reranker
from app.retrieval.search import KeywordIndex
from app.retrieval.types import Passage, RetrievalConfig, RetrievalResult, VideoIndex


class RememberingReranker:
    """Scores each pair once. Do not use it where time is measured."""

    def __init__(self, inner: Reranker) -> None:
        self.name = inner.name
        self._inner = inner
        self._scores: dict[tuple[str, str], float] = {}

    def score(self, query: str, texts: Sequence[str]) -> list[float]:
        new = [t for t in texts if (query, t) not in self._scores]
        for text, score in zip(new, self._inner.score(query, new), strict=True):
            self._scores[query, text] = score
        return [self._scores[query, t] for t in texts]


class Corpus:
    """The lectures of one split under one chunking and embedding configuration."""

    def __init__(
        self,
        benchmark: Benchmark,
        documents: dict[str, TranscriptDocument],
        split: Split,
        chunking: ChunkConfig,
        embedder: SentenceTransformerEmbedder,
    ) -> None:
        self.embedder = embedder
        self.lectures = [v for v in benchmark.videos if v.split == split]
        self.number = {v.youtube_id: i for i, v in enumerate(self.lectures, 1)}
        self.titles = {self.number[v.youtube_id]: v.title for v in self.lectures}
        # Chunk boundaries always come from the untruncated tokenizer and embedder.
        whole = get_embedder(embedder.name)
        self.indexes: dict[str, VideoIndex] = {}
        next_chunk = next_vector = 1
        for lecture in self.lectures:
            document = documents[lecture.youtube_id]
            passages: list[Passage] = []
            owners: dict[int, int] = {}
            pieces: list[tuple[int, str]] = []
            for span in chunk_document(document, chunking, whole, whole):
                text = document.text[span.start : span.end]
                start, end = document.time_range(span)
                tokens = len(whole.offsets(text))
                parts = (
                    [text]
                    if embedder.truncate
                    else windows(whole, text, whole.max_tokens, whole.max_tokens // 5)
                )
                for part in parts:
                    owners[next_vector] = len(passages)
                    pieces.append((next_vector, part))
                    next_vector += 1
                number = self.number[lecture.youtube_id]
                passages.append(
                    Passage(next_chunk, number, text, start, end, tokens, document, span)
                )
                next_chunk += 1
            index = VectorIndex(embedder.dimension)
            index.add(
                [i for i, _ in pieces],
                embedder.embed_documents([p for _, p in pieces]),
            )
            self.indexes[lecture.youtube_id] = VideoIndex(number, passages, index, owners)

    @cached_property
    def _all_keywords(self) -> KeywordIndex:
        return KeywordIndex(list(self.indexes.values()))

    def moment(self, passage: Passage) -> Moment:
        return Moment(self.lectures[passage.video_id - 1].youtube_id, passage.start, passage.end)

    def chunks(self, videos: Sequence[str] | None = None) -> list[Passage]:
        return [p for v in videos or self.indexes for p in self.indexes[v].passages]

    def search(
        self,
        question: Question,
        config: RetrievalConfig,
        reranker: Reranker,
        *,
        whole_split: bool,
        query: str | None = None,
    ) -> RetrievalResult:
        """Search every lecture of the split, or only the question's own."""
        videos = list(self.indexes) if whole_split else question.videos
        return retrieve(
            [self.indexes[v] for v in videos],
            query or question.question,
            config,
            embedder=self.embedder,
            reranker=reranker,
            keywords=(lambda: self._all_keywords) if whole_split else None,
        )
