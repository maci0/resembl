; ---- 10012022 ----
?_2067:
    mov esi, dword [esp+18H]
    push esi
    push 1
    push 4
    push ebx
    call ?_2085
    add esp, 16
    test eax, eax
    jnz ?_2068
    pop edi
    pop esi
    pop ebp
    pop ebx
    pop ecx
    ret
