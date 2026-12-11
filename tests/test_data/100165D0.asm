; ---- 100165D0 ----
?_2502:
    push ebx
    push ebp
    mov ebp, dword [esp+0CH]
    xor ebx, ebx
    push esi
    push edi
    test ebp, ebp
    jnz ?_2503
    pop edi
    pop esi
    pop ebp
    or eax, 0FFFFFFFFH
    pop ebx
    ret
