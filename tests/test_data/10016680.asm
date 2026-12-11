; ---- 10016680 ----
?_2512:
    push ebx
    push ebp
    mov ebp, dword [esp+0CH]
    push esi
    xor ebx, ebx
    push edi
    mov esi, dword [ebp]
    test esi, esi
    jnz ?_2513
    pop edi
    pop esi
    pop ebp
    or eax, 0FFFFFFFFH
    pop ebx
    ret
