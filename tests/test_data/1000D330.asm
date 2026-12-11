; ---- 1000D330 ----
?_1465:
    mov eax, dword [esp+8H]
    test eax, eax
    jz ?_1466
    mov byte [eax], 1
?_1466: xor eax, eax
    ret
    nop
    nop
