; ---- 100065B7 ----
?_0641:
    cmp dword [ebp+8H], ebx
    jnz ?_0642
    pop edi
    pop esi
    xor eax, eax
    pop ebx
    mov esp, ebp
    pop ebp
    ret
