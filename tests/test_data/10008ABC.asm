; ---- 10008ABC ----
?_0882:
    mov esi, dword [eax+7CH]
    test esi, esi
    jnz ?_0883
    pop edi
    pop esi
    pop ebp
    mov eax, 4294967194
    pop ebx
    add esp, 8
    ret
