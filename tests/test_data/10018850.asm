; ---- 10018850 ----
?_2844:
    sub esp, 1052
    push ebx
    push ebp
    xor ebx, ebx
    push esi
    push edi
    mov dword [esp+1CH], ebx
    mov eax, ?_5632
?_2845:
    cmp word [eax], -1
    jz ?_2846
    add eax, 540
    inc ebx
    cmp eax, ?_5656
    jl ?_2845
?_2846: cmp ebx, 768
    mov dword [esp+1CH], ebx
    jnz ?_2849
    xor ebx, ebx
    mov eax, ?_5633
    mov dword [esp+1CH], ebx
?_2847: cmp byte [eax], 15
    jz ?_2848
    add eax, 540
    inc ebx
    cmp eax, ?_5657
    jl ?_2847
?_2848: mov dword [esp+1CH], ebx
?_2849: lea eax, [ebx+ebx*2]
    lea edx, [eax+eax*4]
    lea edx, [edx+edx*8]
    shl edx, 2
    cmp byte [?_5633+edx], 15
    jnz ?_2850
    dec dword [?_5531]
?_2850: cmp ebx, 768
    jnz ?_2851
    push 1
    push ?_5439
    push 9748
    jmp ?_2916
?_2851: lea ebp, [?_5632+edx]
    mov ecx, 135
    xor eax, eax
    mov edi, ebp
    rep stosd
    or esi, 0FFFFFFFFH
    mov word [ebp], -1
    mov dword [?_5634+edx], esi
    lea edx, [?_5643+edx]
    mov ecx, 8
    mov eax, esi
    mov edi, edx
    rep stosd
    mov eax, dword [esp+430H]
    mov edi, dword [?_5531]
    mov word [ebp], bx
    xor ebx, ebx
    mov byte [ebp+2H], al
    mov dword [ebp+170H], ebx
    mov dword [ebp+16CH], ebx
    push eax
    mov eax, dword [?_5380]
    mov dword [ebp+1F0H], ebx
    mov dword [ebp+210H], esi
    mov byte [ebp+215H], bl
    push eax
    lea ecx, [esp+34H]
    inc edi
    mov byte [ebp+216H], bl
    push ?_5438
    mov byte [ebp+217H], bl
    push ecx
    mov dword [?_5531], edi
    mov byte [ebp+218H], 1
    call ?_3039
    lea edx, [esp+3CH]
    push 8
    push edx
    push 9783
    push ?_5397
    call ?_0267
    mov eax, dword [?_5380]
    add esp, 32
    mov dword [ebp+4H], eax
    mov edi, dword [esp+43CH]
    mov cl, byte [esp+448H]
    inc eax
    mov dword [?_5380], eax
    mov al, byte [esp+444H]
    mov dword [ebp+1E4H], 1065353216
    mov byte [ebp+164H], al
    mov al, byte [ebp+2H]
    mov byte [ebp+8H], 100
    cmp al, 3
    mov word [ebp+0AH], di
    mov byte [ebp+166H], bl
    mov byte [ebp+165H], cl
    mov byte [ebp+1F4H], bl
    mov dword [ebp+190H], 4
    mov dword [ebp+194H], ebx
    mov byte [ebp+0DH], 1
    mov dword [ebp+18CH], esi
    mov dword [ebp+20CH], esi
    jz ?_2852
    cmp al, 16
    jz ?_2852
    cmp al, 19
    jnz ?_2853
?_2852: mov dword [ebp+1E8H], 1
    mov byte [ebp+0DH], 2
?_2853: cmp al, 16
    jne ?_2860
    call ?_1322
    mov ebx, eax
    mov byte [ebp+2H], 3
    test ebx, ebx
    je ?_2859
    push 8
    call ?_3022
    mov edx, dword [ebx]
    and eax, 0FFFFH
    mov dword [esp+20H], eax
    mov dword [ebp+1F0H], edx
    mov al, byte [ebx+0D4H]
    lea edi, [ebx+4H]
    mov byte [ebp+164H], al
    mov cl, byte [ebx+0D5H]
    mov byte [ebp+9H], cl
    mov dl, byte [ebx+0D6H]
    or ecx, 0FFFFFFFFH
    xor eax, eax
    mov byte [ebp+0CH], dl
    lea edx, [ebp+30H]
    repne scasb
    not ecx
    sub edi, ecx
    mov eax, ecx
    mov esi, edi
    mov edi, edx
    lea edx, [ebp+40H]
    shr ecx, 2
    rep movsd
    mov ecx, eax
    xor eax, eax
    and ecx, 03H
    rep movsb
    lea edi, [ebx+14H]
    or ecx, 0FFFFFFFFH
    repne scasb
    not ecx
    sub edi, ecx
    mov eax, ecx
    mov esi, edi
    mov edi, edx
    shr ecx, 2
    rep movsd
    mov ecx, eax
    xor eax, eax
    and ecx, 03H
    rep movsb
    lea edi, [ebx+0D7H]
    or ecx, 0FFFFFFFFH
    repne scasb
    not ecx
    sub edi, ecx
    lea eax, [ebx+24H]
    mov edx, ecx
    mov esi, edi
    lea edi, [ebp+1F4H]
    shr ecx, 2
    rep movsd
    mov ecx, edx
    and ecx, 03H
    rep movsb
    mov edx, dword [eax]
    lea ecx, [ebp+80H]
    lea esi, [ebx+2CH]
    lea edi, [ebp+88H]
    mov dword [ecx], edx
    mov al, byte [eax+4H]
    mov byte [ecx+4H], al
    mov ecx, 42
    rep movsd
    call ?_3024
    fmul dword [?_4914]
    mov eax, dword [?_5529]
    mov dword [ebp+1CH], 1148846080
    mov word [ebp+50H], ax
    inc eax
    fadd dword [?_4923]
    mov dword [?_5529], eax
    fstp dword [ebp+1D0H]
    call ?_3025
    fmul dword [?_4920]
    mov dword [ebp+20H], 1094713344
    fadd dword [?_4919]
    fstp dword [ebp+14H]
    fld dword [ebp+1CH]
    fmul qword [?_4940]
    call ?_3298
    push eax
    call ?_3022
    and eax, 0FFFFH
    mov ecx, dword [ebp+1CH]
    mov dword [esp+18H], eax
    mov eax, dword [esp+24H]
    fild dword [esp+18H]
    fld dword [ebp+1CH]
    fmul dword [?_4916]
    add esp, 8
    cmp eax, 2
    mov dword [ebp+18H], ecx
    faddp st1, st(0)
    fld dword [ebp+1CH]
    fmul dword [?_4915]
    fsubp st1, st(0)
    fstp dword [ebp+10H]
    jge ?_2854
    mov byte [ebp+217H], 88
    jmp ?_2855
?_2854: cmp dword [esp+1CH], 4
    jge ?_2855
    mov byte [ebp+217H], 92
?_2855: cmp dword [esp+1CH], 6
    setge dl
    xor eax, eax
    dec edx
    mov ax, word [ebp+0AH]
    and edx, 86H
    mov dword [esp+10H], eax
    add edx, 60
    fild dword [esp+10H]
    mov byte [ebp+217H], dl
    fst dword [esp+24H]
    fcomp dword [ebp+20H]
    fnstsw ax
    test ah, 41H
    jne ?_2928
    fld dword [ebp+1CH]
    fld dword [esp+24H]
    fsub dword [ebp+20H]
    mov ecx, dword [ebp+14H]
    mov dword [esp+28H], ecx
    call ?_3298
    test eax, eax
    jle ?_2857
?_2856: fld dword [esp+28H]
    fdiv st(0), st1
    fxch st1
    dec eax
    fsub dword [esp+28H]
    faddp st1, st(0)
    jnz ?_2856
?_2857: fcom dword [?_4910]
    fnstsw ax
    test ah, 41H
    jz ?_2858
    fstp st0
    fld dword [?_4910]
?_2858: fstp dword [ebp+1CH]
    mov ax, word [ebp]
    pop edi
    pop esi
    pop ebp
    pop ebx
    add esp, 1052
    ret
?_2859: mov ebx, dword [esp+444H]
    mov esi, dword [esp+430H]
    jmp ?_2861
?_2860: mov esi, dword [esp+430H]
    mov ebx, dword [esp+444H]
?_2861: mov al, byte [ebp+2H]
    cmp al, 21
    je ?_2927
    cmp al, 22
    je ?_2927
    mov edx, dword [esp+440H]
    test edx, edx
    jz ?_2863
    xor ecx, ecx
    mov edi, dword [?_5668]
    mov cl, byte [edx]
    add edi, ecx
    lea eax, [ecx+ecx*2]
    shl eax, 4
    add eax, ecx
    lea eax, [eax+eax*2]
    lea eax, [edi+eax*4]
    mov al, byte [eax]
    cmp al, 1
    jz ?_2862
    cmp al, 3
    jbe ?_2863
    cmp al, 23
    jnc ?_2863
    cmp al, 10
    jz ?_2863
    cmp al, 15
    jz ?_2863
    cmp al, 17
    jz ?_2863
    mov dword [ebp+16CH], edx
    jmp ?_2863
?_2862: mov dword [ebp+170H], edx
?_2863: mov al, byte [ebp+166H]
    test al, al
    setne cl
    inc ecx
    cmp esi, 6
    mov byte [ebp+0DH], cl
    jz ?_2864
    cmp esi, 7
    jz ?_2864
    cmp esi, 10
    jge ?_2864
    push 8
    call ?_3022
    add esp, 4
    mov byte [ebp+1B0H], al
?_2864: mov eax, dword [esp+44CH]
    cmp eax, 2
    jnz ?_2865
    push eax
    call ?_3022
    add esp, 4
?_2865: cmp esi, 4
    mov byte [ebp+9H], al
    jl ?_2866
    cmp esi, 11
    jnz ?_2869
?_2866: mov eax, dword [esp+448H]
    test eax, eax
    jz ?_2867
    push eax
    call ?_2770
    add esp, 4
    cmp eax, 2
    jz ?_2869
    jmp ?_2868
?_2867: test ebx, ebx
    jz ?_2869
    push ebx
    call ?_2768
    add esp, 4
    cmp eax, 2
    jz ?_2869
?_2868: mov byte [ebp+9H], al
?_2869: mov edx, dword [esp+434H]
    push edx
    call ?_2817
    mov esi, eax
    mov eax, dword [esp+43CH]
    push eax
    mov dword [esp+28H], esi
    call ?_2817
    add esp, 8
    mov dword [esp+18H], eax
    test esi, esi
    je ?_2895
    test eax, eax
    je ?_2895
    mov byte [ebp+0DH], 1
    mov cl, byte [esi+2H]
    cmp cl, 6
    je ?_2872
    cmp cl, 7
    jz ?_2872
    cmp cl, 5
    jz ?_2872
    mov cl, byte [eax+2H]
    cmp cl, 6
    jz ?_2871
    cmp cl, 7
    jz ?_2871
    cmp cl, 5
    jz ?_2871
    mov cl, byte [esi+0DH]
    mov dl, byte [eax+0DH]
    cmp cl, dl
    jc ?_2870
    mov dl, byte [esi+0CH]
    mov byte [ebp+0CH], dl
    mov eax, dword [esi+1D0H]
    mov dword [ebp+1D0H], eax
    mov cl, byte [esi+217H]
    mov byte [ebp+217H], cl
    jmp ?_2874
?_2870: mov dl, byte [eax+0CH]
    mov byte [ebp+0CH], dl
    mov ecx, dword [eax+1D0H]
    mov dword [ebp+1D0H], ecx
    mov dl, byte [eax+217H]
    mov byte [ebp+217H], dl
    jmp ?_2874
?_2871: mov cl, byte [eax+0CH]
    mov byte [ebp+0CH], cl
    mov edx, dword [eax+1D0H]
    mov dword [ebp+1D0H], edx
    mov al, byte [eax+217H]
    jmp ?_2873
?_2872: mov cl, byte [esi+0CH]
    mov byte [ebp+0CH], cl
    mov edx, dword [esi+1D0H]
    mov dword [ebp+1D0H], edx
    mov al, byte [esi+217H]
?_2873: mov byte [ebp+217H], al
?_2874: mov eax, dword [esp+18H]
    mov edi, dword [esp+20H]
    sub eax, edi
    lea esi, [ebp+88H]
    mov dword [esp+10H], eax
    sub edi, ebp
    mov ebx, 14
?_2875: call ?_3024
    mov ecx, dword [esp+10H]
    lea eax, [edi+esi]
    fld st0
    fsubr qword [?_4938]
    push 10
    fmul dword [eax+ecx]
    fxch st1
    fmul dword [eax]
    faddp st1, st(0)
    fstp dword [esi]
    call ?_3022
    and eax, 0FFFFH
    add esp, 4
    mov dword [esp+24H], eax
    add esi, 12
    fild dword [esp+24H]
    dec ebx
    fadd qword [?_4944]
    fstp dword [esi-4H]
    fld dword [esi-0CH]
    fmul qword [?_4922]
    fstp dword [esi-8H]
    jnz ?_2875
    call ?_3024
    fadd qword [?_4907]
    mov edx, dword [esp+18H]
    mov esi, dword [esp+20H]
    xor eax, eax
    mov ecx, 1
    fmul qword [?_4943]
    mov dword [esp+24H], eax
    mov dword [esp+28H], eax
    lea eax, [edx+81H]
    sub esi, edx
    fst dword [ebp+124H]
    fmul qword [?_4922]
    fstp dword [ebp+128H]
?_2876: mov edi, dword [esp+20H]
    mov ebx, dword [esp+24H]
    mov dl, byte [esi+eax]
    add edi, 128
    cmp dl, byte [edi+ebx]
    jbe ?_2877
    mov dword [esp+24H], ecx
?_2877: mov edi, dword [esp+18H]
    mov ebx, dword [esp+28H]
    mov dl, byte [eax]
    cmp dl, byte [edi+ebx+80H]
    jbe ?_2878
    mov dword [esp+28H], ecx
?_2878: inc ecx
    inc eax
    cmp ecx, 5
    jl ?_2876
    mov eax, dword [esp+20H]
    mov ebx, dword [esp+10H]
    xor esi, esi
    lea edi, [eax+80H]
?_2879: call ?_3024
    mov eax, dword [esp+28H]
    fstp dword [esp+10H]
    cmp esi, eax
    jnz ?_2880
    xor ecx, ecx
    mov cl, byte [edi+ebx]
    mov dword [esp+10H], ecx
    fild dword [esp+10H]
    jmp ?_2882
?_2880: cmp esi, dword [esp+24H]
    jnz ?_2881
    xor edx, edx
    mov dl, byte [edi]
    mov dword [esp+10H], edx
    fild dword [esp+10H]
    jmp ?_2882
?_2881: fld dword [esp+10H]
    fsubr qword [?_4938]
    xor eax, eax
    xor ecx, ecx
    mov al, byte [edi+ebx]
    mov cl, byte [edi]
    mov dword [esp+14H], eax
    fimul dword [esp+14H]
    mov dword [esp+14H], ecx
    fild dword [esp+14H]
    fmul dword [esp+10H]
    faddp st1, st(0)
?_2882: fmul dword [?_4914]
    call ?_3298
    mov byte [esi+ebp+80H], al
    inc esi
    inc edi
    cmp esi, 5
    jl ?_2879
    mov edx, dword [esp+434H]
    mov eax, dword [esp+438H]
    or ecx, 0FFFFFFFFH
    mov dword [ebp+60H], edx
    mov edx, dword [esp+20H]
    mov dword [ebp+64H], eax
    mov dword [ebp+68H], ecx
    mov esi, 3
    mov dword [ebp+6CH], ecx
    lea edi, [edx+68H]
    mov dword [ebp+70H], ecx
    mov dword [ebp+74H], ecx
    mov dword [ebp+78H], ecx
?_2883: mov eax, dword [edi]
    cmp eax, -1
    jz ?_2884
    push eax
    call ?_2817
    mov cl, byte [eax+2H]
    add esp, 4
    cmp cl, 15
    jz ?_2885
    inc esi
    add edi, 4
    cmp esi, 8
    jl ?_2883
    jmp ?_2886
?_2884: mov ecx, dword [esp+20H]
    mov eax, dword [ebp+4H]
    mov dword [ecx+esi*4+5CH], eax
    jmp ?_2886
?_2885: mov eax, dword [esp+20H]
    mov edx, dword [ebp+4H]
    mov dword [eax+esi*4+5CH], edx
?_2886: mov ecx, dword [esp+18H]
    mov esi, 3
    lea edi, [ecx+68H]
?_2887: mov eax, dword [edi]
    cmp eax, -1
    jz ?_2888
    push eax
    call ?_2817
    mov cl, byte [eax+2H]
    add esp, 4
    cmp cl, 15
    jz ?_2889
    inc esi
    add edi, 4
    cmp esi, 8
    jl ?_2887
    jmp ?_2890
?_2888: mov ecx, dword [esp+18H]
    mov edx, dword [ebp+4H]
    mov dword [ecx+esi*4+5CH], edx
    jmp ?_2891
?_2889: mov ecx, dword [esp+18H]
    mov eax, dword [ebp+4H]
    mov dword [ecx+esi*4+5CH], eax
?_2890: mov ecx, dword [esp+18H]
?_2891: mov dword [ebp+7CH], 0
    mov al, byte [ecx+2H]
    cmp al, 6
    jz ?_2892
    cmp al, 7
    jz ?_2892
    cmp al, 5
    jz ?_2892
    mov eax, dword [esp+20H]
    mov dx, word [eax+50H]
    mov word [ebp+50H], dx
    mov cl, byte [eax+58H]
    inc cl
    mov byte [ebp+58H], cl
    mov edx, dword [eax+54H]
    mov dword [ebp+54H], edx
    jmp ?_2893
?_2892: mov ax, word [ecx+50H]
    mov word [ebp+50H], ax
    mov dl, byte [ecx+58H]
    inc dl
    mov byte [ebp+58H], dl
    mov eax, dword [ecx+54H]
    mov dword [ebp+54H], eax
?_2893: mov dword [ebp+1CH], 1148846080
    call ?_3025
    fmul dword [?_4920]
    mov ecx, dword [esp+18H]
    mov edx, dword [esp+20H]
    fadd dword [?_4919]
    fmul dword [?_4942]
    fld dword [ecx+14H]
    fadd dword [edx+14H]
    mov dword [ebp+20H], 1094713344
    fmul qword [?_4940]
    faddp st1, st(0)
    fstp dword [ebp+14H]
    fld dword [ebp+1CH]
    fmul qword [?_4940]
    call ?_3298
    push eax
    call ?_3022
    and eax, 0FFFFH
    add esp, 4
    mov dword [esp+14H], eax
    mov eax, dword [ebp+1CH]
    fild dword [esp+14H]
    fld dword [ebp+1CH]
    fmul dword [?_4916]
    xor ebx, ebx
    mov dword [ebp+18H], eax
    xor esi, esi
    faddp st1, st(0)
    fld dword [ebp+1CH]
    fmul dword [?_4915]
    fsubp st1, st(0)
    fstp dword [ebp+10H]
?_2894: xor ecx, ecx
    push 64
    mov cx, word [ebp]
    lea edi, [ecx+esi]
    call ?_3022
    sub al, 32
    mov byte [?_5691+edi], 0
    mov byte [?_5674+edi], al
    xor eax, eax
    mov ax, word [ebp]
    push 64
    lea edx, [eax+eax*2]
    shl edx, 8
    lea edi, [edx+ebx]
    call ?_3022
    add esp, 8
    sub al, 32
    add esi, 768
    inc ebx
    cmp esi, 589824
    mov byte [?_5674+edi], al
    mov byte [?_5691+edi], 0
    jl ?_2894
    push 32
    call ?_3022
    mov cl, 127
    mov esi, dword [esp+24H]
    sub cl, al
    xor eax, eax
    mov ax, word [ebp]
    push 32
    lea edx, [eax+eax*2]
    xor eax, eax
    mov ax, word [esi]
    shl edx, 8
    mov byte [?_5674+edx+eax], cl
    call ?_3022
    mov cl, 127
    push 32
    sub cl, al
    xor eax, eax
    mov ax, word [esi]
    lea edx, [eax+eax*2]
    xor eax, eax
    mov ax, word [ebp]
    shl edx, 8
    mov byte [?_5674+edx+eax], cl
    call ?_3022
    mov cl, 127
    mov esi, dword [esp+24H]
    sub cl, al
    xor eax, eax
    mov ax, word [ebp]
    push 32
    lea edx, [eax+eax*2]
    xor eax, eax
    mov ax, word [esi]
    shl edx, 8
    mov byte [?_5674+edx+eax], cl
    call ?_3022
    mov cl, 127
    add esp, 16
    sub cl, al
    xor eax, eax
    mov ax, word [esi]
    lea edx, [eax+eax*2]
    shl edx, 8
    xor eax, eax
    mov ax, word [ebp]
    mov byte [?_5674+edx+eax], cl
    jmp ?_2919
?_2895: mov cl, byte [esp+448H]
    mov byte [ebp+164H], bl
    and ebx, 0FFH
    mov byte [ebp+166H], 0
    push ebx
    mov byte [ebp+165H], cl
    call ?_2778
    push 8
    mov ebx, eax
    call ?_3022
    mov cl, byte [ebp+2H]
    add esp, 8
    and eax, 0FFFFH
    cmp cl, 3
    jz ?_2898
    cmp ebx, 11
    jz ?_2897
    cmp ebx, 12
    jz ?_2897
    cmp eax, 3
    jge ?_2896
    mov byte [ebp+217H], 62
    jmp ?_2903
?_2896: cmp eax, 6
    setge dl
    dec edx
    and edx, 08H
    add edx, 78
    jmp ?_2902
?_2897: cmp eax, 4
    setge al
    dec eax
    and al, 0FFFFFFF8H
    add eax, 86
    mov byte [ebp+217H], al
    jmp ?_2903
?_2898: cmp ebx, 11
    jz ?_2900
    cmp ebx, 12
    jz ?_2900
    cmp eax, 3
    jge ?_2899
    mov byte [ebp+217H], 60
    jmp ?_2903
?_2899: cmp eax, 6
    setge cl
    dec ecx
    and ecx, 04H
    add ecx, 88
    mov byte [ebp+217H], cl
    jmp ?_2903
?_2900: cmp eax, 3
    jge ?_2901
    mov byte [ebp+217H], 88
    jmp ?_2903
?_2901: cmp eax, 6
    setge dl
    dec edx
    and edx, 0FFFFFF9AH
    add edx, 194
?_2902: mov byte [ebp+217H], dl
?_2903: lea edi, [ebx*8]
    lea esi, [ebp+88H]
    sub edi, ebx
    mov ebx, 14
    shl edi, 4
    add edi, ?_4941
?_2904: call ?_3024
    fld dword [edi+4H]
    fsub dword [edi]
    push 10
    fmulp st1, st(0)
    fadd dword [edi]
    fstp dword [esi]
    call ?_3022
    and eax, 0FFFFH
    add esp, 4
    mov dword [esp+14H], eax
    add edi, 8
    fild dword [esp+14H]
    add esi, 12
    dec ebx
    fadd qword [?_4944]
    fstp dword [esi-4H]
    fld dword [esi-0CH]
    fmul qword [?_4922]
    fstp dword [esi-8H]
    jnz ?_2904
    call ?_3024
    fadd qword [?_4907]
    xor ebx, ebx
    xor esi, esi
    fmul qword [?_4943]
    fst dword [ebp+124H]
    fmul qword [?_4922]
    fstp dword [ebp+128H]
?_2905: xor eax, eax
    push 64
    mov ax, word [ebp]
    lea edi, [eax+esi]
    call ?_3022
    sub al, 32
    mov byte [?_5691+edi], 0
    mov byte [?_5674+edi], al
    xor eax, eax
    mov ax, word [ebp]
    push 64
    lea ecx, [eax+eax*2]
    shl ecx, 8
    lea edi, [ecx+ebx]
    call ?_3022
    add esp, 8
    sub al, 32
    add esi, 768
    inc ebx
    cmp esi, 589824
    mov byte [?_5674+edi], al
    mov byte [?_5691+edi], 0
    jl ?_2905
    push 2
    call ?_3022
    add esp, 4
    mov byte [ebp+0CH], al
    call ?_3024
    fmul dword [?_4914]
    mov eax, dword [esp+448H]
    test eax, eax
    fadd dword [?_4923]
    fstp dword [ebp+1D0H]
    jz ?_2907
    mov eax, dword [esp+444H]
    test eax, eax
    jnz ?_2907
    xor esi, esi
?_2906: xor eax, eax
    mov al, byte [ebp+165H]
    lea edx, [eax+eax*2]
    mov al, byte [?_5393+esi+edx*2]
    push eax
    call ?_2814
    add esp, 4
    mov byte [esi+ebp+80H], al
    inc esi
    cmp esi, 5
    jl ?_2906
    jmp ?_2909
?_2907: xor esi, esi
?_2908: xor eax, eax
    mov al, byte [ebp+164H]
    lea ecx, [eax+eax*2]
    mov dl, byte [?_5391+esi+ecx*2]
    push edx
    call ?_2814
    add esp, 4
    mov byte [esi+ebp+80H], al
    inc esi
    cmp esi, 5
    jl ?_2908
?_2909: mov esi, dword [esp+430H]
    cmp esi, 6
    jz ?_2910
    cmp esi, 7
    jz ?_2910
    xor eax, eax
    mov al, byte [ebp+164H]
    lea eax, [eax+eax*2]
    mov cl, byte [?_5392+eax*2]
    mov byte [ebp+0DH], cl
?_2910: mov edx, dword [esp+438H]
    lea edi, [ebp+5CH]
    mov ecx, 8
    or eax, 0FFFFFFFFH
    rep stosd
    mov dword [ebp+64H], edx
    mov edx, dword [esp+18H]
    test edx, edx
    mov byte [ebp+58H], 1
    jz ?_2913
    mov al, byte [edx+58H]
    lea ecx, [edx+68H]
    inc al
    mov byte [ebp+58H], al
    mov eax, 3
?_2911: cmp dword [ecx], -1
    jz ?_2912
    inc eax
    add ecx, 4
    cmp eax, 8
    jl ?_2911
    jmp ?_2913
?_2912: mov ecx, dword [ebp+4H]
    mov dword [edx+eax*4+5CH], ecx
?_2913: cmp esi, 6
    jz ?_2915
    cmp esi, 7
    jz ?_2915
    cmp esi, 5
    jz ?_2915
    cmp esi, 10
    jl ?_2914
    mov word [ebp+50H], 32767
    jmp ?_2918
?_2914: mov eax, dword [?_5529]
    mov word [ebp+50H], ax
    inc eax
    mov dword [?_5529], eax
    jmp ?_2918
?_2915: mov eax, dword [?_5530]
    cmp eax, 16
    jl ?_2917
    push 1
    push ?_5437
    push 10224
?_2916: push ?_5397
    call ?_0267
    add esp, 16
    or ax, 0FFFFH
    pop edi
    pop esi
    pop ebp
    pop ebx
    add esp, 1052
    ret
?_2917: mov edx, eax
    or dh, 0FFFFFF80H
    inc eax
    mov word [ebp+50H], dx
    mov dword [?_5530], eax
?_2918: mov dword [ebp+1CH], 1148846080
    call ?_3025
    fmul dword [?_4920]
    mov dword [ebp+20H], 1094713344
    fadd dword [?_4919]
    fstp dword [ebp+14H]
    fld dword [ebp+1CH]
    fmul qword [?_4940]
    call ?_3298
    push eax
    call ?_3022
    and eax, 0FFFFH
    push 16
    mov dword [esp+1CH], eax
    mov eax, dword [ebp+1CH]
    fild dword [esp+1CH]
    fld dword [ebp+1CH]
    fmul dword [?_4916]
    mov dword [ebp+18H], eax
    faddp st1, st(0)
    fld dword [ebp+1CH]
    fmul dword [?_4915]
    fsubp st1, st(0)
    fstp dword [ebp+10H]
    call ?_3022
    add esp, 8
?_2919: push 16
    call ?_3022
    xor ecx, ecx
    add esp, 4
    mov cx, word [ebp+0AH]
    mov dword [esp+14H], ecx
    fild dword [esp+14H]
    fst dword [esp+24H]
    fcomp dword [ebp+20H]
    fnstsw ax
    test ah, 41H
    jnz ?_2923
    fld dword [ebp+1CH]
    fld dword [esp+24H]
    fsub dword [ebp+20H]
    mov edx, dword [ebp+14H]
    mov dword [esp+10H], edx
    call ?_3298
    test eax, eax
    jle ?_2921
?_2920: fld dword [esp+10H]
    fdiv st(0), st1
    fxch st1
    dec eax
    fsub dword [esp+10H]
    faddp st1, st(0)
    jnz ?_2920
?_2921: fcom dword [?_4910]
    fnstsw ax
    test ah, 41H
    jz ?_2922
    fstp st0
    fld dword [?_4910]
?_2922: fstp dword [ebp+1CH]
?_2923: lea ecx, [ebp+1B4H]
    xor eax, eax
    push ebp
    mov dword [ecx], eax
    mov dword [ecx+4H], eax
    mov dword [ecx+8H], eax
    mov dword [ecx+0CH], eax
    call ?_1265
    mov al, byte [ebp+2H]
    add esp, 4
    cmp al, 3
    jz ?_2924
    cmp al, 4
    jz ?_2924
    cmp al, 2
    jz ?_2924
    cmp al, 19
    jnz ?_2925
?_2924: push 3
    call ?_3022
    and eax, 0FFFFH
    add esp, 4
    mov cl, byte [eax+ebp+82H]
    lea eax, [eax+ebp+82H]
    add cl, 42
    mov byte [eax], cl
?_2925: mov esi, dword [esp+1CH]
    cmp esi, 65535
    jnz ?_2926
    push 1
    push ?_5436
    push 10348
    push ?_5397
    call ?_0267
    add esp, 16
?_2926: mov edx, dword [?_5380]
    add ebp, 48
    push ebp
    push edx
    lea eax, [esp+34H]
    push ?_5435
    push eax
    call ?_3039
    lea ecx, [esp+3CH]
    push 8
    push ecx
    push 10376
    push ?_5397
    call ?_0267
    add esp, 32
    mov ax, si
    pop edi
    pop esi
    pop ebp
    pop ebx
    add esp, 1052
    ret
?_2927: mov edx, dword [esp+434H]
    push ebp
    push edi
    and eax, 0FFH
    push edx
    push eax
    call ?_2079
    add esp, 16
?_2928: mov ax, word [ebp]
    pop edi
    pop esi
    pop ebp
    pop ebx
    add esp, 1052
    ret
    nop
    nop
    nop
    nop
    nop
    nop
    nop
