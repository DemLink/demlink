# Learning job (S20). Build context: backend/
FROM public.ecr.aws/lambda/python:3.12

COPY requirements.txt ./
COPY learning/requirements.txt ./learning/
# The job draws no charts, so matplotlib stays out of the image.
RUN sed -i '/^matplotlib/d' learning/requirements.txt \
    && pip install --no-cache-dir -r learning/requirements.txt

COPY app ./app
COPY config ./config
COPY learning ./learning

CMD ["learning.job.handler"]
