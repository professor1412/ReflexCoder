# LangChain LCEL runnable composition
https://reference.langchain.com/python/langchain-core/runnables/base/Runnable
LangChain Expression Language composes runnable objects with the pipe operator. The output of each stage becomes the next input. For an LCEL chain, wrap ordinary Python callables with RunnableLambda. RunnableParallel maps named branches to runnables receiving the same input. Use invoke for a single input or batch for a list of inputs. Test with local fake responses instead of a live provider.
