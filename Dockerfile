FROM rocker/r-ver:4.4.3

# Install system dependencies (combining from both current Dockerfiles)
RUN apt update && apt install -y \
    # R system dependencies (from Dockerfile.r) \
    libcurl4-openssl-dev \
    libssl-dev \
    libxml2-dev \
    libfontconfig1-dev \
    libharfbuzz-dev \
    libfribidi-dev \
    libfreetype6-dev \
    libpng-dev \
    libtiff5-dev \
    libjpeg-dev \
    libgit2-dev \
    pandoc \
    cmake \
    # Python dependencies (from Dockerfile.python) \
    python3 \
    python3-pip \
    python3-dev \
    gcc \
    g++ \
    curl \
    # Additional dependencies for rpy2 to work properly \
    python3-venv \
    gfortran \
    libblas-dev \
    liblapack-dev \
    && rm -rf /var/lib/apt/lists/*

# Create symbolic links for python/pip
RUN ln -sf /usr/bin/python3 /usr/bin/python && \
    ln -sf /usr/bin/pip3 /usr/bin/pip

# Set environment variables for R
ENV R_HOME=/usr/local/lib/R
ENV R_LIBS_USER=/usr/local/lib/R/site-library
ENV LD_LIBRARY_PATH=/usr/local/lib/R/lib:$LD_LIBRARY_PATH

# Create shared directories
RUN mkdir -p /shared /usr/local/lib/R/site-library

# The server runs as this unprivileged user, not root. It owns the R site library (so packages
# can be installed/updated at run time), /shared and /app. Created before the big installs so
# nothing has to be chown -R'ed afterwards (that would copy every file into a new layer).
RUN useradd --create-home --gid staff bluesky \
    && chown -R bluesky:staff /shared /usr/local/lib/R/site-library \
    && mkdir -p /app && chown bluesky:staff /app

# Install BlueSky R package from GitHub (as the app user, into the site library it owns)
USER bluesky
RUN Rscript -e "install.packages('remotes', repos='https://cloud.r-project.org/')" && \
    Rscript -e "remotes::install_github('BlueSkyStatistics/BlueSky')"

USER root

# Set working directory for Python app
WORKDIR /app

# https://docs.astral.sh/uv/guides/integration/docker/#non-editable-installs
ENV UV_SYSTEM_PYTHON=1
# Install Python package manager
RUN pip install uv --break-system-packages

USER bluesky

# Copy Python project files
COPY --chown=bluesky:staff pyproject.toml uv.lock ./

# Set environment variables for Python/rpy2 (following your current setup)
ENV UV_NO_CACHE=true
ENV PYTHONPATH=/app
ENV R_HOME_DIR=$R_HOME
ENV R_SHELL_HTTP_PORT=8000

# Install Python dependencies with uv
RUN uv sync --locked

# Copy application files
COPY --chown=bluesky:staff ./*.py ./
COPY --chown=bluesky:staff py2r ./py2r

# Expose port for HTTP server (Electron will connect to this)
EXPOSE $R_SHELL_HTTP_PORT

# Run the HTTP-based console (no Rserve needed, uses local rpy2)
CMD ["uv", "run", "console_http.py", "8000"]
