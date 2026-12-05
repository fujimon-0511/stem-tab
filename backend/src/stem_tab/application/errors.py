class ApplicationError(Exception):
    pass


class JobNotFound(ApplicationError):
    def __init__(self, job_id: str) -> None:
        super().__init__(f"ジョブが見つかりません: {job_id}")
        self.job_id = job_id


class UnsupportedAudioFormat(ApplicationError):
    pass
