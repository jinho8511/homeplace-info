# homeplace-info

홈플레이스 공구 정보 정적 사이트 (https://info.homeplace.kr)

- `gen.py`: '공구 일정' 시트(data/sheet.json, 커밋하지 않음)를 읽어 `docs/`에 브랜드·카테고리 페이지, sitemap.xml을 생성
- `docs/`: GitHub Pages 배포 폴더 (main 브랜치 /docs)
- 갱신: 예약 작업이 하루 2회 시트를 읽어 다시 생성 후 커밋
