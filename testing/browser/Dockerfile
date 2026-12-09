FROM mcr.microsoft.com/playwright/python:v1.51.0-noble
WORKDIR /tests
RUN pip install --no-cache-dir playwright==1.51.0 pytest==8.3.5 pytest-html==4.1.1
COPY test_browser.py .
CMD ["python","-m","pytest","-v","--junitxml=/reports/browser.xml","--html=/reports/browser.html","--self-contained-html"]
