; ---- 10017240 ----
?_2627:
    push ebx
    push esi
    mov esi, dword [esp+0CH]
    xor ebx, ebx
    cmp esi, ebx
    jnz ?_2628
    pop esi
    or eax, 0FFFFFFFFH
    pop ebx
    ret
