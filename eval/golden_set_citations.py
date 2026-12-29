"""
Golden set for the citations check: real references, and altered copies.

Labels follow from how each case was made. "verified" copies the details that
Crossref or arXiv publish. "mismatch" changes one detail of a real entry.
"not_found" uses an identifier or title that does not exist. "unverified" is
something HalluCheck must refuse to fetch or cannot compare.

"held_out" cases exist to measure, so never tune on them.
"""

V, M, N, X = "verified", "mismatch", "not_found", "unverified"


def _case(number, split, label, text):
    return {"id": f"case_{number:02}", "split": split, "expected": label, "text": text}


GOLDEN_SET = [
    _case(1, "dev", V, "LeCun, Y., Bengio, Y., & Hinton, G. (2015). Deep learning. Nature, 521, 436-444. https://doi.org/10.1038/nature14539"),
    _case(2, "dev", M, "LeCun, Y., Bengio, Y., & Hinton, G. (2011). Deep learning. Nature, 521, 436-444. https://doi.org/10.1038/nature14539"),
    _case(3, "dev", M, "Marsden, T., & Hinton, G. (2015). Deep learning. Nature. https://doi.org/10.1038/nature14539"),
    _case(4, "dev", M, "Jumper, J., et al. (2021). A survey of protein crystals in cold water. Nature. https://doi.org/10.1038/s41586-021-03819-2"),
    _case(5, "dev", V, "Vaswani, A., et al. (2017). Attention is all you need. arXiv:1706.03762"),
    _case(6, "dev", M, "Vaswani, A., et al. (2017). Convolution is all you need for translation. arXiv:1706.03762"),
    _case(7, "dev", N, "Orlov, P. (2020). Sparse gradients in shallow lakes. https://doi.org/10.1038/nature99999999"),
    _case(8, "dev", V, "He, K., Zhang, X., Ren, S., & Sun, J. (2016). Deep residual learning for image recognition. CVPR."),
    _case(9, "dev", N, "Brown, Q. (2021). A totally imaginary study of paper clips in the Andes. Journal of Paper Clips."),
    _case(10, "dev", V, "The language is described at https://www.python.org/about/"),
    _case(11, "dev", N, "See https://www.python.org/this-page-does-not-exist-zz for details."),
    _case(12, "dev", X, "The dashboard is at http://127.0.0.1/admin"),
    _case(13, "held_out", V, "Silver, D., et al. (2016). Mastering the game of Go with deep neural networks and tree search. Nature. doi:10.1038/nature16961"),
    _case(14, "held_out", M, "Silver, D., et al. (2016). Mastering the game of chess by reading old newspapers. Nature. doi:10.1038/nature16961"),
    _case(15, "held_out", V, "Harris, C. R., et al. (2020). Array programming with NumPy. Nature. https://doi.org/10.1038/s41586-020-2649-2"),
    _case(16, "held_out", M, "Harris, C. R., et al. (2009). Array programming with NumPy. Nature. https://doi.org/10.1038/s41586-020-2649-2"),
    _case(17, "held_out", V, "Hochreiter, S., & Schmidhuber, J. (1997). Long short-term memory. Neural Computation. https://doi.org/10.1162/neco.1997.9.8.1735"),
    _case(18, "held_out", M, "Hochreiter, S., & Goldberg, R. (1997). Long short-term memory. Neural Computation. https://doi.org/10.1162/neco.1997.9.8.1735"),
    _case(19, "held_out", V, "Devlin, J., et al. (2018). BERT: Pre-training of deep bidirectional transformers for language understanding. arXiv:1810.04805"),
    _case(20, "held_out", M, "Devlin, J., et al. (2012). BERT: Pre-training of deep bidirectional transformers for language understanding. arXiv:1810.04805"),
    _case(21, "held_out", N, "Keller, M. (2024). Reversible attention for tiny models. arXiv:2413.99999"),
    _case(22, "held_out", N, "Doe, J. (2022). Gene editing in moonlight. Science. https://doi.org/10.1126/science.99999999"),
    _case(23, "held_out", N, "Haskins, V. (2018). Seventeen ways to misplace a lighthouse keeper's umbrella. Coastal Letters."),
    _case(24, "held_out", X, "Internal notes: http://192.168.1.10/notes"),
]
