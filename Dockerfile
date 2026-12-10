# ThermOS AI website + API image. app/static holds the web data and tiles; the ward simulator and site feasibility
# also need the pipeline outputs: mount the data root and point THERMOS_DATA at it, e.g.
#   docker run -p 8000:8000 -v /path/to/thermos-data:/data -e THERMOS_DATA=/data thermos-ai
FROM mambaorg/micromamba:1.5-jammy
COPY --chown=$MAMBA_USER:$MAMBA_USER environment.yml /tmp/env.yml
RUN micromamba install -y -n base -f /tmp/env.yml && micromamba clean -a -y
WORKDIR /app
COPY --chown=$MAMBA_USER:$MAMBA_USER . /app
ENV PYTHONPATH=/app/src
EXPOSE 8000
CMD ["python", "-m", "uvicorn", "api.main:app", "--host", "0.0.0.0", "--port", "8000"]
# Legacy Streamlit prototype instead: docker run -p 8501:8501 thermos-ai bash -c "cd app && streamlit run Home.py --server.port 8501 --server.address 0.0.0.0"
