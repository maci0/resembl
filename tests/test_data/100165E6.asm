; ---- 100165E6 ----
?_2503:
    mov esi, dword [ebp]
    test esi, esi
    jnz ?_2504
    pop edi
    pop esi
    pop ebp
    or eax, 0FFFFFFFFH
    pop ebx
    ret
