; ---- 1000D31F ----
?_1463:
    mov eax, dword [esp+8H]
    test eax, eax
    jz ?_1464
    mov byte [eax], 1
?_1464: xor eax, eax
    ret
    nop
    nop
    nop
