"""College codes and Markdown formatting for aggregate reports."""
COLLEGES={'1':'文學院','2':'理學院','3':'工學院','4':'管理學院','5':'資訊電機學院','6':'地球科學學院','7':'客家學院','8':'生醫理工學院'}


def markdown_table(df):
    clean=lambda value:str(value).replace('|','／').replace('\n',' ')
    return '\n'.join(['| '+' | '.join(map(clean,df.columns))+' |',
        '| '+' | '.join(['---']*len(df.columns))+' |']+
        ['| '+' | '.join(map(clean,row))+' |' for row in df.itertuples(index=False,name=None)])
