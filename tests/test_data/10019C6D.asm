; ---- 10019C6D ----
?_2974:
    push esi
    xor esi, esi
    mov ecx, ?_5633
?_2975: mov dl, byte [ecx+162H]
    test dl, dl
    jz ?_2976
    cmp dword [ecx+16AH], edi
    jnz ?_2976
    mov dl, byte [ecx]
    cmp dl, 6
    jz ?_2977
    cmp dl, 7
    jz ?_2977
    cmp dl, 1
    jz ?_2977
    cmp dl, 2
    jz ?_2977
?_2976: add ecx, 540
    inc esi
    cmp ecx, ?_5657
    jl ?_2975
    pop esi
    pop edi
    ret
