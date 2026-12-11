; ---- 100124E7 ----
?_2089:
    push esi
    push 1
    lea eax, [edi+28H]
    push 8
    push eax
    call ?_2085
    add esp, 16
    test eax, eax
    jnz ?_2090
    pop edi
    pop esi
    pop ebp
    pop ebx
    pop ecx
    ret
