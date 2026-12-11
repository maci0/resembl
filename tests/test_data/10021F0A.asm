; ---- 10021F0A ----
?_4553:
    mov eax, dword [esp+4H]
    sub eax, 932
    jz ?_4557
    sub eax, 4
    jz ?_4556
    sub eax, 13
    jz ?_4555
    dec eax
    jz ?_4554
    xor eax, eax
    ret
?_4554: mov eax, 1028
    ret
?_4555: mov eax, 1042
    ret
?_4556: mov eax, 2052
    ret
