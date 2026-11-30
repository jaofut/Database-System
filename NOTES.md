# Módulo 1
Na escrita das funções iniciais (gravador e leitor) as maiores dificuldades foram: nos confundimos com os modos de abertura da função open, esquecemos do cabeçalho e registro de tamanho fixo no primeiro commit, mas a principal dificuldade foi preencher a páginas com bytes de valores nulo.

-Resposta do exercício: O registro foi parar no byte 8208 (ou no 17º byte da página 2)

-17/09/2026: maior desafio foi refatorar o que já haviamos feito e implementar todos os testes. 

# Módulo 2
-01/10/2026: foi criada a classe Cache que servirá para diminuir o número de acessos ao disco e consequentemente aumentar o desempenho do banco de dados. Foram testadas todas as funcionalidades. Sentimos dificuldade na implementação da classe, por isso usamos integralmente o esqueleto disponibilizado. O maior desafio foi a realização do teste de modificação dentro de um frame e teste do método solta quando sujou=true, pois englobou todos os conceitos desse módulo. Muitas dúvidas foram esclarecidas(adequações no pager com a exclusão do método sync de dentro de alguns métodos e início de uma visão mais concreta em relação ao projeto)

# Módulo 3
-13/10/2026 : foi criada a classe ArvoreBMais que servirá como estrutura para as inserções e atualizações do banco. A maior dificuldade foi compreender inicialmente como iria se dar a junção da teoria de estrutura de dados (árvore b+) com a prática (POO) no minidb.

# Módulo 4
-03/11/2026: foram criadas as classes tokenizador, parser , Resultado, minidb(executor), que servirão para possibilitar detecções de erros sintáticos, léxicos e semânticos, e também, irão possibilitar a execução de comandos. A maior dificuldade foi a diferenciação dos tipos de erros e a concepção da ideia do executor.

# Tópico 6
-29/11/2026: foram implementados ORDER BY com ordenação externa, COUNT, SUM e GROUP BY no SELECT, junto com o WHERE de igualdade que já existia. Foi criada a classe OrdenadorExterno (ordenacao_externa.py) e foram alterados o tokenizador, o parser, a análise semântica (agora com o PlanoSelect) e o executor. A decisão de projeto mais difícil foi limitar a memória da ordenação: as linhas vão para um buffer com limite em bytes (por padrão a capacidade do cache e as vezes o tamanho da página), quando o buffer enche ele é ordenado e gravado como uma run em um arquivo temporário, e no final as runs são intercaladas com heapq.merge. Quando existem mais runs do que o número de vias da intercalação são feitas passadas intermediárias, e se tudo cabe no buffer nada vai para o disco. Para a ordem decrescente foi preciso criar a classe _Desc, que inverte a comparação, porque não dá para trocar o sinal de um texto. O GROUP BY foi feito com um dicionário em memória, uma entrada por grupo, que é mais simples e lê a tabela uma vez só, mas a memória cresce com o número de grupos. No SELECT agregado toda coluna precisa estar no GROUP BY e o SUM só aceita coluna INT. ORDER, BY, ASC, DESC, GROUP, COUNT e SUM viraram palavras reservadas. O pager, o cache, o catálogo e a árvore B+ não precisaram mudar. Não foram implementados HAVING, AVG, MIN, MAX e LIMIT. Os testes estão em test_ordenacao_agregacao.py e test_executor.py.
